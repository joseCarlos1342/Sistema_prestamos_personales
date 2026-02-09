/**
 * Sistema de Lazy Loading para Optimización de Rendimiento
 * Carga contenido bajo demanda para mejorar velocidad inicial
 */

// Prevenir declaración duplicada
if (typeof window.LazyLoadingManager !== 'undefined') {
    console.warn('LazyLoadingManager already loaded, skipping...');
} else {

    class LazyLoadingManager {
        constructor() {
            this.observers = new Map();
            this.loadingQueue = new Set();
            this.loadedModules = new Set();
            this.init();
        }

        init() {
            this.setupIntersectionObserver();
            this.setupTableLazyLoading();
            this.setupImageLazyLoading();
            this.setupModuleLazyLoading();
        }

        escapeHtml(text) {
            if (!text) return text;
            return String(text)
                .replace(/&/g, "&amp;")
                .replace(/</g, "&lt;")
                .replace(/>/g, "&gt;")
                .replace(/"/g, "&quot;")
                .replace(/'/g, "&#039;");
        }

        /**
         * Fetch con timeout para evitar esperas indefinidas
         * @param {string} url - URL a cargar
         * @param {number} timeout - Tiempo máximo en ms (default: 10000)
         * @returns {Promise<Response>}
         */
        async fetchWithTimeout(url, timeout = 10000) {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), timeout);

            try {
                const response = await fetch(url, { signal: controller.signal });
                clearTimeout(timeoutId);
                return response;
            } catch (error) {
                clearTimeout(timeoutId);
                if (error.name === 'AbortError') {
                    throw new Error(`Timeout: La carga de ${url} excedió ${timeout}ms`);
                }
                throw error;
            }
        }

        setupIntersectionObserver() {
            // Observer para elementos que entran en viewport
            this.contentObserver = new IntersectionObserver(
                (entries) => {
                    entries.forEach(entry => {
                        if (entry.isIntersecting) {
                            this.loadLazyContent(entry.target);
                        }
                    });
                },
                {
                    rootMargin: '50px',
                    threshold: 0.1
                }
            );

            // Observer para tablas grandes
            this.tableObserver = new IntersectionObserver(
                (entries) => {
                    entries.forEach(entry => {
                        if (entry.isIntersecting) {
                            this.loadTableChunk(entry.target);
                        }
                    });
                },
                {
                    rootMargin: '100px',
                    threshold: 0
                }
            );
        }

        // ===== LAZY LOADING DE CONTENIDO =====
        setupContentLazyLoading() {
            const lazyElements = document.querySelectorAll('[data-lazy-load]');
            lazyElements.forEach(element => {
                this.contentObserver.observe(element);
            });
        }

        async loadLazyContent(element) {
            const loadType = element.dataset.lazyLoad;
            const loadUrl = element.dataset.lazyUrl;

            if (this.loadingQueue.has(element)) return;
            this.loadingQueue.add(element);

            // Mostrar skeleton/loading
            this.showContentSkeleton(element);

            try {
                let content = '';

                switch (loadType) {
                    case 'dashboard-stats':
                        content = await this.loadDashboardStats();
                        break;
                    case 'client-loans':
                        content = await this.loadClientLoans(element.dataset.clientId);
                        break;
                    case 'loan-payments':
                        content = await this.loadLoanPayments(element.dataset.loanId);
                        break;
                    case 'monthly-report':
                        content = await this.loadMonthlyReport(element.dataset.month);
                        break;
                    case 'url':
                        if (loadUrl) {
                            content = await this.loadFromUrl(loadUrl);
                        }
                        break;
                    default:
                        console.warn(`Tipo de lazy loading desconocido: ${loadType}`);
                }

                this.renderLazyContent(element, content);

            } catch (error) {
                this.showContentError(element, error.message);
            } finally {
                this.loadingQueue.delete(element);
                this.contentObserver.unobserve(element);
            }
        }

        showContentSkeleton(element) {
            const skeletonType = element.dataset.skeletonType || 'default';
            // nosemgrep: javascript.browser.security.improper-innerhtml
            element.innerHTML = this.generateSkeleton(skeletonType);
        }

        generateSkeleton(type) {
            switch (type) {
                case 'stats':
                    return `
                    <div class="skeleton-stats">
                        <div class="row">
                            <div class="col-3"><div class="skeleton skeleton-card"></div></div>
                            <div class="col-3"><div class="skeleton skeleton-card"></div></div>
                            <div class="col-3"><div class="skeleton skeleton-card"></div></div>
                            <div class="col-3"><div class="skeleton skeleton-card"></div></div>
                        </div>
                    </div>
                `;
                case 'table':
                    return `
                    <div class="skeleton-table">
                        ${Array(5).fill().map(() => `
                            <div class="skeleton-row">
                                <div class="skeleton skeleton-text"></div>
                                <div class="skeleton skeleton-text"></div>
                                <div class="skeleton skeleton-text"></div>
                            </div>
                        `).join('')}
                    </div>
                `;
                case 'chart':
                    return `<div class="skeleton skeleton-chart"></div>`;
                default:
                    return `
                    <div class="skeleton-default">
                        <div class="skeleton skeleton-text"></div>
                        <div class="skeleton skeleton-text"></div>
                        <div class="skeleton skeleton-text" style="width: 60%;"></div>
                    </div>
                `;
            }
        }

        renderLazyContent(element, content) {
            // Safe: content comes from trusted internal server endpoints
            // nosemgrep: javascript.browser.security.improper-innerhtml
            // nosemgrep: javascript.browser.security.improper-innerhtml
            element.innerHTML = content; // Safe: content comes from trusted internal server endpoints
            element.classList.add('lazy-loaded');

            // Ejecutar scripts si los hay
            this.executeScripts(element);

            // Disparar evento personalizado
            element.dispatchEvent(new CustomEvent('lazyLoaded', {
                detail: { element }
            }));
        }

        showContentError(element, message) {
            element.innerHTML = `
            <div class="lazy-load-error">
                <i class="fas fa-exclamation-triangle"></i>
                <p>Error cargando contenido: ${this.escapeHtml(message)}</p>
                <button class="btn btn-sm btn-outline-primary" onclick="location.reload()">
                    Reintentar
                </button>
            </div>
        `;
        }

        // ===== LAZY LOADING DE TABLAS =====
        setupTableLazyLoading() {
            const largeTables = document.querySelectorAll('[data-lazy-table]');
            largeTables.forEach(table => {
                this.setupLazyTable(table);
            });
        }

        setupLazyTable(table) {
            const tbody = table.querySelector('tbody');
            const totalRows = parseInt(table.dataset.totalRows || 0);
            const chunkSize = parseInt(table.dataset.chunkSize || 20);
            
            // Si no hay tbody (ej: contenedor de tarjetas), usar el propio table
            const container = tbody || table;
            const selector = tbody ? 'tr' : '.cal-payment-card, .loan-card, article';
            const loadedRows = container.querySelectorAll(selector).length;

            if (totalRows <= loadedRows) return; // Ya está completa

            // Crear placeholder para más filas - diferente estructura para tablas vs contenedores
            let loadMoreElement;
            const triggerId = table.id || 'table_' + Date.now();
            
            if (tbody) {
                // Para tablas, crear una fila
                loadMoreElement = document.createElement('tr');
                loadMoreElement.className = 'lazy-load-more-row';
                loadMoreElement.innerHTML = `
                <td colspan="100%" class="text-center py-3">
                    <div class="lazy-load-trigger" data-table-id="${triggerId}">
                        <div class="loading-placeholder">
                            <div class="skeleton skeleton-text"></div>
                            <small>Cargando más registros...</small>
                        </div>
                    </div>
                </td>
            `;
            } else {
                // Para contenedores de tarjetas, crear un div
                loadMoreElement = document.createElement('div');
                loadMoreElement.className = 'lazy-load-more-container';
                loadMoreElement.innerHTML = `
                <div class="lazy-load-trigger" data-table-id="${triggerId}">
                    <div class="loading-placeholder">
                        <div class="skeleton skeleton-text"></div>
                        <small>Cargando más registros...</small>
                    </div>
                </div>
            `;
            }

            container.appendChild(loadMoreElement);

            // Observar el trigger
            const trigger = loadMoreElement.querySelector('.lazy-load-trigger');
            this.tableObserver.observe(trigger);
        }

        async loadTableChunk(trigger) {
            const tableId = trigger.dataset.tableId;
            let table = document.getElementById(tableId);
            
            // Si no hay tabla por ID, buscar tabla o contenedor padre
            if (!table) {
                table = trigger.closest('table') || trigger.closest('[data-lazy-table]');
            }
            
            // Soporte para tbody o contenedor directo
            const container = table.querySelector('tbody') || table;

            try {
                // Contar elementos existentes (filas o tarjetas)
                const selector = container.tagName === 'TBODY' ? 'tr:not(.lazy-load-more-row)' : '.cal-payment-card';
                const offset = container.querySelectorAll(selector).length;
                const chunkSize = parseInt(table.dataset.chunkSize || 20);
                const dataType = table.dataset.lazyTable;

                // Obtener cursor
                const items = container.querySelectorAll(selector);
                const lastItem = items[items.length - 1];
                let lastId = null;
                let lastVal = null;

                if (lastItem) {
                    lastId = lastItem.dataset.loanId || 
                             lastItem.dataset.paymentId || 
                             lastItem.dataset.consolidationId ||
                             lastItem.dataset.paymentCardId; // ID genérico para tarjetas
                    lastVal = lastItem.dataset.clientName;
                }

                // Detectar modo para calendario móvil
                let mode = null;
                if (dataType === 'calendar' && container.classList.contains('cal-cards-list')) {
                    mode = 'cards';
                }

                const newRows = await this.loadTableData(dataType, offset, chunkSize, lastId, lastVal, mode);

                if (newRows.length > 0) {
                    // Insertar nuevas filas/tarjetas antes del trigger
                    const tempContainer = document.createElement('div');
                    tempContainer.innerHTML = newRows;

                    const triggerElement = trigger.closest('tr') || trigger.closest('.lazy-load-more-container') || trigger;
                    
                    Array.from(tempContainer.children).forEach(item => {
                        container.insertBefore(item, triggerElement);
                        item.classList.add('fade-in');
                    });

                    // Verificar si hay más datos
                    const totalRows = parseInt(table.dataset.totalRows || 0);
                    const currentRows = container.querySelectorAll(selector).length;

                    if (currentRows >= totalRows) {
                        triggerElement.remove();
                        this.tableObserver.unobserve(trigger);
                    }
                } else {
                    // No more data
                    const triggerElement = trigger.closest('tr') || trigger.closest('.lazy-load-more-container') || trigger;
                    triggerElement.remove();
                    this.tableObserver.unobserve(trigger);
                    this.announceLoadComplete(table, 'All available data loaded');
                }

            } catch (error) {
                console.error('Lazy loading error:', error);
                trigger.innerHTML = `
                <div class="text-danger" role="alert">
                    <span class="error-icon" aria-hidden="true">⚠️</span>
                    Error loading data: ${this.escapeHtml(error.message)}
                </div>
            `;
                this.announceError('Failed to load more items');
            }
        }

        // ===== IMAGE LAZY LOADING =====
        setupImageLazyLoading() {
            const lazyImages = document.querySelectorAll('img[data-lazy-src]');

            const imageObserver = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        this.loadLazyImage(entry.target);
                        imageObserver.unobserve(entry.target);
                    }
                });
            });

            lazyImages.forEach(img => {
                imageObserver.observe(img);
            });
        }

        loadLazyImage(img) {
            const src = img.dataset.lazySrc;
            const placeholder = img.src;

            img.style.opacity = '0.5';

            const tempImg = new Image();
            tempImg.onload = () => {
                img.src = src;
                img.style.opacity = '1';
                img.classList.add('lazy-loaded');
                img.removeAttribute('data-lazy-src');
            };

            tempImg.onerror = () => {
                img.alt = 'Error cargando imagen';
                img.style.opacity = '1';
            };

            tempImg.src = src;
        }

        // ===== LAZY LOADING DE MÓDULOS JS =====
        setupModuleLazyLoading() {
            const lazyModules = document.querySelectorAll('[data-lazy-module]');
            lazyModules.forEach(element => {
                this.contentObserver.observe(element);
            });
        }

        async loadLazyModule(moduleName) {
            // Lazy module loading disabled - modules folder doesn't exist
            console.log(`📦 Lazy module loading disabled for: ${moduleName}`);
            return;
        }

        loadScript(url) {
            return new Promise((resolve, reject) => {
                const script = document.createElement('script');
                script.src = url;
                script.onload = resolve;
                script.onerror = reject;
                document.head.appendChild(script);
            });
        }

        // ===== FUNCIONES DE CARGA DE DATOS =====
        async loadDashboardStats() {
            // Simular carga de estadísticas del dashboard
            return new Promise((resolve) => {
                setTimeout(() => {
                    resolve(`
                    <div class="row">
                        <div class="col-md-3">
                            <div class="card text-center">
                                <div class="card-body">
                                    <h3 class="text-primary">156</h3>
                                    <p class="mb-0">Préstamos Activos</p>
                                </div>
                            </div>
                        </div>
                        <div class="col-md-3">
                            <div class="card text-center">
                                <div class="card-body">
                                    <h3 class="text-success">$2,450,000</h3>
                                    <p class="mb-0">Cartera Total</p>
                                </div>
                            </div>
                        </div>
                        <div class="col-md-3">
                            <div class="card text-center">
                                <div class="card-body">
                                    <h3 class="text-warning">23</h3>
                                    <p class="mb-0">Vencidos</p>
                                </div>
                            </div>
                        </div>
                        <div class="col-md-3">
                            <div class="card text-center">
                                <div class="card-body">
                                    <h3 class="text-info">89</h3>
                                    <p class="mb-0">Clientes</p>
                                </div>
                            </div>
                        </div>
                    </div>
                `);
                }, 800);
            });
        }

        async loadClientLoans(clientId) {
            // Cargar préstamos de un cliente específico
            try {
                const response = await this.fetchWithTimeout(`/api/client/${clientId}/loans`);
                if (response.ok) {
                    const data = await response.json();
                    return this.renderClientLoans(data.loans);
                }
            } catch (error) {
                throw new Error('Error cargando préstamos del cliente');
            }
        }

        async loadLoanPayments(loanId) {
            // Cargar historial de pagos de un préstamo
            try {
                const response = await this.fetchWithTimeout(`/api/loan/${loanId}/payments`);
                if (response.ok) {
                    const data = await response.json();
                    return this.renderLoanPayments(data.payments);
                }
            } catch (error) {
                throw new Error('Error cargando historial de pagos');
            }
        }

        async loadTableData(dataType, offset, limit, lastId = null, lastVal = null, mode = null) {
            // Cargar datos de tabla paginados con soporte para cursores
            try {
                let url = `/api/lazy/${dataType}?offset=${offset}&limit=${limit}`;
                if (lastId) url += `&last_id=${lastId}`;
                if (lastVal) url += `&last_val=${encodeURIComponent(lastVal)}`;
                if (mode) url += `&mode=${mode}`;
                
                const response = await this.fetchWithTimeout(url);
                if (response.ok) {
                    const data = await response.json();
                    return data.html || '';
                }
            } catch (error) {
                throw new Error('Error cargando datos de tabla');
            }
            return '';
        }

        async loadFromUrl(url) {
            const response = await this.fetchWithTimeout(url);
            if (response.ok) {
                return await response.text();
            }
            throw new Error(`Error cargando desde ${url}`);
        }

        executeScripts(container) {
            const scripts = container.querySelectorAll('script');
            scripts.forEach(script => {
                const newScript = document.createElement('script');
                if (script.src) {
                    newScript.src = script.src;
                } else {
                    newScript.textContent = script.textContent;
                }
                script.parentNode.replaceChild(newScript, script);
            });
        }

        // ===== UTILIDADES =====
        preloadContent(selector) {
            // Precargar contenido antes de que sea necesario
            const elements = document.querySelectorAll(selector);
            elements.forEach(element => {
                if (element.dataset.lazyLoad) {
                    this.loadLazyContent(element);
                }
            });
        }

        refreshLazyElements() {
            // Re-observar nuevos elementos lazy loading
            this.setupContentLazyLoading();
            this.setupTableLazyLoading();
            this.setupImageLazyLoading();
        }
    }

    // Inicializar lazy loading
    const lazyLoader = new LazyLoadingManager();

    // API global
    window.LazyLoader = {
        preload: (selector) => lazyLoader.preloadContent(selector),
        refresh: () => lazyLoader.refreshLazyElements(),
        loadModule: (name) => lazyLoader.loadLazyModule(name)
    };

    // Auto-refresh cuando se añade contenido dinámico
    document.addEventListener('DOMContentLoaded', () => {
        lazyLoader.setupContentLazyLoading();
    });

    // CSS para lazy loading
    const lazyLoadingStyles = `
<style>
.skeleton-stats .row > div {
    margin-bottom: 1rem;
}

.skeleton-table .skeleton-row {
    display: flex;
    gap: 1rem;
    margin-bottom: 0.5rem;
    padding: 0.5rem 0;
}

.skeleton-chart {
    height: 200px;
    border-radius: var(--radio-md);
}

.skeleton-default {
    padding: 1rem;
}

.lazy-loaded {
    animation: fadeInUp 0.5s ease;
}

@keyframes fadeInUp {
    from {
        opacity: 0;
        transform: translateY(20px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

.lazy-load-error {
    text-align: center;
    padding: 2rem;
    color: var(--color-error);
}

.lazy-load-more-row {
    background: var(--color-gris-muy-claro);
}

.loading-placeholder {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.5rem;
}

img[data-lazy-src] {
    transition: opacity 0.3s ease;
}

/* Mejoras para skeleton loading */
.skeleton-card {
    height: 120px;
}

.skeleton-row > .skeleton {
    flex: 1;
}
</style>
`;

    document.head.insertAdjacentHTML('beforeend', lazyLoadingStyles);

} // Fin del bloque de protección contra duplicación