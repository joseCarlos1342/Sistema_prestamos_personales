/**
 * Sistema de Búsqueda Avanzado con Debounce
 * Búsqueda en tiempo real optimizada para rendimiento
 */

class AdvancedSearchSystem {
    constructor() {
        this.searchInstances = new Map();
        this.searchHistory = JSON.parse(localStorage.getItem('search_history') || '[]');
        this.init();
    }

    init() {
        this.setupGlobalSearch();
        this.attachSearchListeners();
    }

    setupGlobalSearch() {
        // Configurar búsquedas automáticas para inputs comunes
        const searchSelectors = [
            '[data-search="clients"]',
            '[data-search="loans"]',
            '[data-search="payments"]',
            '.search-input',
            'input[placeholder*="buscar" i]',
            'input[placeholder*="search" i]'
        ];

        searchSelectors.forEach(selector => {
            const inputs = document.querySelectorAll(selector);
            inputs.forEach(input => {
                if (input.dataset.search === 'disabled') return;
                this.setupSearchInput(input);
            });
        });
    }

    setupSearchInput(input, options = {}) {
        if (input.dataset.search === 'disabled') {
            console.log('[Search] System disabled for input:', input.id || 'anonymous');
            return;
        }

        const config = {
            debounceDelay: 300,
            minLength: 2,
            maxResults: 10,
            searchType: input.dataset.search || 'general',
            showHistory: true,
            highlightResults: true,
            ...options
        };

        const searchId = input.id || `search_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;

        this.searchInstances.set(searchId, {
            input,
            config,
            debounceTimer: null,
            lastQuery: '',
            isLoading: false,
            resultsContainer: null
        });

        this.attachInputListeners(searchId);
        this.createResultsContainer(searchId);
    }

    attachInputListeners(searchId) {
        const instance = this.searchInstances.get(searchId);
        const { input, config } = instance;

        // Input event con debounce
        input.addEventListener('input', (e) => {
            this.handleSearchInput(searchId, e.target.value);
        });

        // Focus event - mostrar historial
        input.addEventListener('focus', () => {
            if (config.showHistory && input.value.length === 0) {
                this.showSearchHistory(searchId);
            }
        });

        // Blur event - ocultar resultados con delay
        input.addEventListener('blur', () => {
            setTimeout(() => {
                this.hideResults(searchId);
            }, 200);
        });

        // Keyboard navigation
        input.addEventListener('keydown', (e) => {
            this.handleKeyboardNavigation(searchId, e);
        });
    }

    handleSearchInput(searchId, query) {
        const instance = this.searchInstances.get(searchId);
        const { config } = instance;

        // Limpiar timer anterior
        if (instance.debounceTimer) {
            clearTimeout(instance.debounceTimer);
        }

        // Si la query es muy corta, limpiar resultados
        if (query.length < config.minLength) {
            this.hideResults(searchId);
            return;
        }

        // Si es la misma query, no buscar de nuevo
        if (query === instance.lastQuery) {
            return;
        }

        // Mostrar loading
        this.showLoading(searchId);

        // Debounce la búsqueda
        instance.debounceTimer = setTimeout(() => {
            this.performSearch(searchId, query);
        }, config.debounceDelay);
    }

    async performSearch(searchId, query) {
        const instance = this.searchInstances.get(searchId);
        instance.lastQuery = query;
        instance.isLoading = true;

        try {
            let results = [];

            // Realizar búsqueda según el tipo
            switch (instance.config.searchType) {
                case 'clients':
                    results = await this.searchClients(query);
                    break;
                case 'loans':
                    results = await this.searchLoans(query);
                    break;
                case 'payments':
                    results = await this.searchPayments(query);
                    break;
                default:
                    results = await this.searchGeneral(query);
                    break;
            }

            // Limitar resultados
            results = results.slice(0, instance.config.maxResults);

            // Guardar en historial
            this.addToHistory(query, instance.config.searchType);

            // Mostrar resultados
            this.showResults(searchId, results, query);

        } catch (error) {
            console.error('Error en búsqueda:', error);
            this.showError(searchId, 'Error en la búsqueda');
        } finally {
            instance.isLoading = false;
        }
    }

    async searchClients(query) {
        // 1. Búsqueda local primero (DOM)
        const localResults = this.searchLocalClients(query);
        if (localResults.length > 0) {
            return localResults;
        }

        // 2. Si estamos offline o la búsqueda local falló, usar IndexedDB
        if (!navigator.onLine || (typeof OfflineStore !== 'undefined')) {
            try {
                const offlineClients = await OfflineStore.getClients();
                const filtered = offlineClients.filter(c =>
                    c.nombre.toLowerCase().includes(query.toLowerCase())
                ).map(c => ({
                    id: c.nombre,
                    title: c.nombre,
                    subtitle: `Riesgo: ${c.categoria_riesgo} | Préstamos: ${c.prestamos_activos}`,
                    type: 'client',
                    url: `/clientes/${encodeURIComponent(c.nombre)}/detalle`
                }));

                if (filtered.length > 0) return filtered;
            } catch (e) {
                console.warn('[Search] Error en búsqueda offline de clientes:', e);
            }
        }

        // 3. Búsqueda en servidor (solo si hay conexión)
        if (navigator.onLine) {
            try {
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 10000);

                const response = await fetch(`${window.location.origin}/api/search/clients?q=${encodeURIComponent(query)}`, {
                    signal: controller.signal
                });
                clearTimeout(timeoutId);

                if (response.ok) {
                    const data = await response.json();
                    return data.results || [];
                }
            } catch (error) {
                console.error('Error buscando clientes en servidor:', error);
            }
        }

        return [];
    }

    searchLocalClients(query) {
        const results = [];
        const rows = document.querySelectorAll('[data-client-id], .client-row');

        rows.forEach(row => {
            const name = row.querySelector('.client-name')?.textContent || row.textContent || '';
            const id = row.dataset.clientId || '';

            if (name.toLowerCase().includes(query.toLowerCase())) {
                results.push({
                    id: id,
                    title: name.trim(),
                    subtitle: 'Resultado local',
                    type: 'client',
                    url: id ? `/clientes/${encodeURIComponent(name.trim())}/detalle` : '#'
                });
            }
        });

        return results;
    }

    async searchLoans(query) {
        const results = [];

        // 1. Búsqueda local (DOM)
        const loanRows = document.querySelectorAll('[data-loan-id]');
        loanRows.forEach(row => {
            const client = row.querySelector('.loan-client')?.textContent || '';
            const id = row.dataset.loanId;
            const amount = row.querySelector('.loan-amount')?.textContent || '';

            if (client.toLowerCase().includes(query.toLowerCase()) || id?.includes(query)) {
                results.push({
                    id: id,
                    title: `Préstamo #${id}`,
                    subtitle: `${client} - ${amount}`,
                    type: 'loan',
                    url: `/prestamos/historial/${id}`
                });
            }
        });

        if (results.length > 0) return results;

        // 2. Búsqueda en IndexedDB (Offline fallback)
        if (!navigator.onLine || (typeof OfflineStore !== 'undefined')) {
            try {
                const offlineLoans = await OfflineStore.getLoans();
                const filtered = offlineLoans.filter(l =>
                    l.nombre_cliente.toLowerCase().includes(query.toLowerCase()) ||
                    String(l.id).includes(query)
                ).map(l => ({
                    id: l.id,
                    title: `Préstamo #${l.id} (${l.nombre_cliente})`,
                    subtitle: `Saldo: $${l.saldo_pendiente.toLocaleString()}`,
                    type: 'loan',
                    url: `/prestamos/historial/${l.id}`
                }));

                if (filtered.length > 0) return filtered;
            } catch (e) {
                console.warn('[Search] Error en búsqueda offline de préstamos:', e);
            }
        }

        return [];
    }

    async searchPayments(query) {
        // Implementar búsqueda de abonos (opcional)
        return [];
    }

    async searchGeneral(query) {
        // Búsqueda general que combina todos los tipos
        const clientResults = await this.searchClients(query);
        const loanResults = await this.searchLoans(query);

        return [...clientResults, ...loanResults];
    }

    createResultsContainer(searchId) {
        const instance = this.searchInstances.get(searchId);
        const { input } = instance;

        const container = document.createElement('div');
        container.className = 'search-results-dropdown';
        container.id = `search-results-${searchId}`;

        // Posicionar relativamente al input
        input.parentNode.style.position = 'relative';
        input.parentNode.appendChild(container);

        instance.resultsContainer = container;
    }

    showResults(searchId, results, query) {
        const instance = this.searchInstances.get(searchId);
        const container = instance.resultsContainer;
        const highlightEnabled = instance.config.highlightResults;

        if (results.length === 0) {
            container.innerHTML = `
                <div class="search-result-item no-results">
                    <i class="fas fa-search"></i>
                    No se encontraron resultados para "${query}"
                </div>
            `;
        } else {
            container.innerHTML = results.map(result => `
                <div class="search-result-item" data-url="${result.url}" data-type="${result.type}">
                    <div class="result-icon">
                        ${this.getResultIcon(result.type)}
                    </div>
                    <div class="result-content">
                        <div class="result-title">${this.highlightQuery(result.title, query, highlightEnabled)}</div>
                        <div class="result-subtitle">${result.subtitle}</div>
                    </div>
                </div>
            `).join('');

            // Agregar event listeners a los resultados
            container.querySelectorAll('.search-result-item').forEach(item => {
                if (item.dataset.url) {
                    item.addEventListener('click', () => {
                        window.location.href = item.dataset.url;
                    });
                }
            });
        }

        container.style.display = 'block';
        container.classList.add('show');
    }

    showSearchHistory(searchId) {
        const instance = this.searchInstances.get(searchId);
        const container = instance.resultsContainer;

        if (this.searchHistory.length === 0) return;

        const recentSearches = this.searchHistory
            .filter(item => !instance.config.searchType || item.type === instance.config.searchType)
            .slice(0, 5);

        container.innerHTML = `
            <div class="search-history-header">Búsquedas recientes</div>
            ${recentSearches.map(item => `
                <div class="search-result-item search-history-item" data-query="${item.query}">
                    <div class="result-icon">
                        <i class="fas fa-history"></i>
                    </div>
                    <div class="result-content">
                        <div class="result-title">${item.query}</div>
                        <div class="result-subtitle">${item.type}</div>
                    </div>
                </div>
            `).join('')}
        `;

        // Event listeners para historial
        container.querySelectorAll('.search-history-item').forEach(item => {
            item.addEventListener('click', () => {
                instance.input.value = item.dataset.query;
                this.handleSearchInput(searchId, item.dataset.query);
            });
        });

        container.style.display = 'block';
        container.classList.add('show');
    }

    showLoading(searchId) {
        const instance = this.searchInstances.get(searchId);
        const container = instance.resultsContainer;

        container.innerHTML = `
            <div class="search-result-item loading">
                <div class="inline-spinner"></div>
                <span>Buscando...</span>
            </div>
        `;
        container.style.display = 'block';
    }

    showError(searchId, message) {
        const instance = this.searchInstances.get(searchId);
        const container = instance.resultsContainer;

        container.innerHTML = `
            <div class="search-result-item error">
                <i class="fas fa-exclamation-triangle"></i>
                ${message}
            </div>
        `;
        container.style.display = 'block';
    }

    hideResults(searchId) {
        const instance = this.searchInstances.get(searchId);
        if (instance && instance.resultsContainer) {
            instance.resultsContainer.style.display = 'none';
            instance.resultsContainer.classList.remove('show');
        }
    }

    /**
     * Resalta la query en el texto
     * @param {string} text - Texto donde buscar
     * @param {string} query - Query a resaltar
     * @param {boolean} highlightEnabled - Si el resaltado está habilitado
     * @returns {string} Texto con resaltado HTML
     */
    highlightQuery(text, query, highlightEnabled = true) {
        if (!query || !highlightEnabled) return text;

        // Escapar caracteres especiales de regex para evitar errores
        const escapedQuery = query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const regex = new RegExp(`(${escapedQuery})`, 'gi');
        return text.replace(regex, '<mark>$1</mark>');
    }

    getResultIcon(type) {
        const icons = {
            client: '<i class="fas fa-user"></i>',
            loan: '<i class="fas fa-money-bill-wave"></i>',
            payment: '<i class="fas fa-coins"></i>',
            general: '<i class="fas fa-search"></i>'
        };
        return icons[type] || icons.general;
    }

    handleKeyboardNavigation(searchId, event) {
        const instance = this.searchInstances.get(searchId);
        const container = instance.resultsContainer;

        if (!container || container.style.display === 'none') return;

        const items = container.querySelectorAll('.search-result-item:not(.no-results):not(.loading):not(.error)');
        const currentActive = container.querySelector('.search-result-item.active');
        let activeIndex = currentActive ? Array.from(items).indexOf(currentActive) : -1;

        switch (event.key) {
            case 'ArrowDown':
                event.preventDefault();
                activeIndex = Math.min(activeIndex + 1, items.length - 1);
                this.setActiveResult(items, activeIndex);
                break;

            case 'ArrowUp':
                event.preventDefault();
                activeIndex = Math.max(activeIndex - 1, 0);
                this.setActiveResult(items, activeIndex);
                break;

            case 'Enter':
                if (currentActive && currentActive.dataset.url) {
                    event.preventDefault();
                    window.location.href = currentActive.dataset.url;
                }
                break;

            case 'Escape':
                this.hideResults(searchId);
                instance.input.blur();
                break;
        }
    }

    setActiveResult(items, activeIndex) {
        items.forEach(item => item.classList.remove('active'));
        if (items[activeIndex]) {
            items[activeIndex].classList.add('active');
            items[activeIndex].scrollIntoView({ block: 'nearest' });
        }
    }

    addToHistory(query, type) {
        // Evitar duplicados recientes
        this.searchHistory = this.searchHistory.filter(item =>
            item.query !== query || item.type !== type
        );

        // Agregar al inicio
        this.searchHistory.unshift({
            query,
            type,
            timestamp: Date.now()
        });

        // Limitar historial a 50 items
        this.searchHistory = this.searchHistory.slice(0, 50);

        // Guardar en localStorage
        localStorage.setItem('search_history', JSON.stringify(this.searchHistory));
    }

    clearHistory() {
        this.searchHistory = [];
        localStorage.removeItem('search_history');
    }

    attachSearchListeners() {
        // Auto-detectar nuevos inputs de búsqueda
        const observer = new MutationObserver(mutations => {
            mutations.forEach(mutation => {
                mutation.addedNodes.forEach(node => {
                    if (node.nodeType === Node.ELEMENT_NODE) {
                        const searchInputs = node.querySelectorAll('[data-search], .search-input');
                        searchInputs.forEach(input => {
                            if (input.dataset.search !== 'disabled' && !this.hasSearchSetup(input)) {
                                this.setupSearchInput(input);
                            }
                        });
                    }
                });
            });
        });

        observer.observe(document.body, {
            childList: true,
            subtree: true
        });
    }

    hasSearchSetup(input) {
        for (const [id, instance] of this.searchInstances) {
            if (instance.input === input) {
                return true;
            }
        }
        return false;
    }
}

// Inicializar sistema de búsqueda
const searchSystem = new AdvancedSearchSystem();

// API global
window.Search = {
    setup: (input, options) => searchSystem.setupSearchInput(input, options),
    clearHistory: () => searchSystem.clearHistory(),
    addCustomSearch: (type, searchFunction) => {
        searchSystem[`search${type.charAt(0).toUpperCase() + type.slice(1)}`] = searchFunction;
    }
};

// CSS para el sistema de búsqueda
const searchStyles = `
<style>
.search-results-dropdown {
    position: absolute;
    top: 100%;
    left: 0;
    right: 0;
    background: white;
    border: 1px solid #dee2e6;
    border-top: none;
    border-radius: 0 0 8px 8px;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
    max-height: 400px;
    overflow-y: auto;
    z-index: 1000;
    display: none;
    opacity: 0;
    transform: translateY(-10px);
    transition: all 0.2s ease;
}

.search-results-dropdown.show {
    opacity: 1;
    transform: translateY(0);
}

.search-result-item {
    display: flex;
    align-items: center;
    padding: 12px 16px;
    cursor: pointer;
    border-bottom: 1px solid #f0f0f0;
    transition: background 0.2s ease;
}

.search-result-item:hover,
.search-result-item.active {
    background: var(--color-gris-muy-claro);
}

.search-result-item:last-child {
    border-bottom: none;
}

.search-result-item.no-results,
.search-result-item.loading,
.search-result-item.error {
    justify-content: center;
    color: var(--texto-secundario);
    cursor: default;
}

.search-result-item.error {
    color: var(--color-error);
}

.result-icon {
    margin-right: 12px;
    color: var(--color-primario);
    width: 20px;
    text-align: center;
}

.result-content {
    flex: 1;
}

.result-title {
    font-weight: 500;
    color: var(--texto-principal);
    margin-bottom: 2px;
}

.result-title mark {
    background: var(--color-warning-claro);
    padding: 1px 3px;
    border-radius: 2px;
}

.result-subtitle {
    font-size: 0.875rem;
    color: var(--texto-secundario);
}

.search-history-header {
    padding: 8px 16px;
    font-size: 0.8rem;
    font-weight: 600;
    color: var(--texto-secundario);
    background: var(--color-gris-muy-claro);
    border-bottom: 1px solid #f0f0f0;
}

.search-history-item .result-icon {
    opacity: 0.5;
}

/* Mejorar apariencia de inputs de búsqueda */
.search-input,
input[data-search] {
    transition: all 0.2s ease;
}

.search-input:focus,
input[data-search]:focus {
    border-color: var(--color-primario);
    box-shadow: 0 0 0 0.2rem rgba(52, 152, 219, 0.25);
}

/* Responsive */
@media (max-width: 768px) {
    .search-results-dropdown {
        max-height: 250px;
        font-size: 0.9rem;
    }
    
    .search-result-item {
        padding: 10px 12px;
    }
}
</style>
`;

document.head.insertAdjacentHTML('beforeend', searchStyles);