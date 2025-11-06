/**
 * Sistema de Shortcuts de Teclado
 * Navegación rápida y acciones con teclado
 */

class KeyboardShortcuts {
    constructor() {
        this.shortcuts = new Map();
        this.isEnabled = true;
        this.modal = null;
        this.init();
    }

    init() {
        this.setupDefaultShortcuts();
        this.attachEventListeners();
        this.createHelpModal();
    }

    setupDefaultShortcuts() {
        // Navegación principal (usando Alt para evitar conflictos del navegador)
        this.addShortcut('alt+d', () => this.navigate('/dashboard_unificado'), 'Ir al Dashboard');
        this.addShortcut('alt+p', () => this.navigate('/nuevo'), 'Nuevo Préstamo');
        this.addShortcut('alt+a', () => this.navigate('/abonar'), 'Registrar Abono');
        this.addShortcut('alt+c', () => this.navigate('/clientes'), 'Gestión de Clientes');
        this.addShortcut('alt+r', () => this.navigate('/alertas'), 'Ver Alertas');
        this.addShortcut('alt+s', () => this.navigate('/simulador'), 'Simulador de Préstamos');
        
        // Acciones rápidas
        this.addShortcut('alt+f', () => this.focusSearch(), 'Buscar');
        this.addShortcut('ctrl+enter', () => this.submitForm(), 'Enviar Formulario');
        this.addShortcut('ctrl+/', () => this.showHelp(), 'Mostrar Ayuda');
        
        // Funciones especiales
        this.addShortcut('f5', () => this.refreshData(), 'Actualizar Datos');
        this.addShortcut('ctrl+shift+p', () => this.printPage(), 'Imprimir Página');
        
        // Navegación por tablas
        this.addShortcut('j', () => this.navigateTable('down'), 'Siguiente fila (tabla)');
        this.addShortcut('k', () => this.navigateTable('up'), 'Anterior fila (tabla)');
        this.addShortcut('enter', () => this.selectTableRow(), 'Seleccionar fila');
        
        // Acciones rápidas especiales
        this.addShortcut('alt+1', () => this.quickAction('dashboard'), 'Dashboard Rápido');
        this.addShortcut('alt+2', () => this.quickAction('search-client'), 'Buscar Cliente');
    }

    addShortcut(keys, action, description) {
        const normalizedKeys = this.normalizeKeys(keys);
        this.shortcuts.set(normalizedKeys, {
            action,
            description,
            keys: keys.toUpperCase()
        });
    }

    normalizeKeys(keys) {
        return keys.toLowerCase()
            .replace(/\s+/g, '')
            .split('+')
            .sort()
            .join('+');
    }

    attachEventListeners() {
        document.addEventListener('keydown', (e) => {
            // Verificaciones más robustas
            if (!this.isEnabled) return;
            
            // No interceptar si el usuario está escribiendo
            if (this.isTyping(e.target)) return;
            
            // No interceptar si hay modales abiertos (más específico)
            if (document.querySelector('.modal.show, .modal[style*="display: flex"]')) return;
            
            // No interceptar si el evento ya fue procesado
            if (e.defaultPrevented) return;
            
            const keys = this.getKeysFromEvent(e);
            const shortcut = this.shortcuts.get(keys);
            
            if (shortcut) {
                // Prevenir el comportamiento por defecto del navegador
                e.preventDefault();
                e.stopImmediatePropagation();
                
                try {
                    console.log(`🎹 Ejecutando atajo: ${shortcut.keys}`);
                    shortcut.action();
                    
                    // Solo mostrar feedback en página principal para evitar intrusión
                    if (window.location.pathname === '/' || window.location.pathname === '/dashboard_unificado') {
                        this.showShortcutFeedback(shortcut.keys);
                    }
                } catch (error) {
                    console.error('❌ Error ejecutando shortcut:', error);
                    if (typeof Alerts !== 'undefined') {
                        Alerts.error('Error ejecutando atajo de teclado');
                    }
                }
            }
        }, true); // Usar capture phase para mayor prioridad

        // Deshabilitar shortcuts cuando hay modales abiertos
        document.addEventListener('show.bs.modal', () => {
            this.isEnabled = false;
        });

        document.addEventListener('hidden.bs.modal', () => {
            this.isEnabled = true;
        });
    }

    getKeysFromEvent(e) {
        const keys = [];
        
        if (e.ctrlKey || e.metaKey) keys.push('ctrl');
        if (e.altKey) keys.push('alt');
        if (e.shiftKey) keys.push('shift');
        
        const key = e.key.toLowerCase();
        if (key !== 'control' && key !== 'alt' && key !== 'shift' && key !== 'meta') {
            keys.push(key === ' ' ? 'space' : key);
        }
        
        return keys.sort().join('+');
    }

    isTyping(element) {
        // Lista más completa de elementos donde NO interceptar teclas
        const typingElements = ['INPUT', 'TEXTAREA', 'SELECT'];
        const typingTypes = ['text', 'password', 'email', 'number', 'search', 'tel', 'url'];
        
        if (typingElements.includes(element.tagName)) {
            // Para inputs, verificar que sea un tipo editable
            if (element.tagName === 'INPUT') {
                const inputType = (element.type || 'text').toLowerCase();
                return typingTypes.includes(inputType);
            }
            return true;
        }
        
        // Verificar contenido editable
        if (element.contentEditable === 'true' || element.isContentEditable) {
            return true;
        }
        
        // Verificar si está dentro de un elemento editable
        if (element.closest('[contenteditable="true"]')) {
            return true;
        }
        
        // Verificar role="textbox"
        if (element.getAttribute('role') === 'textbox') {
            return true;
        }
        
        return false;
    }

    // Acciones de navegación
    navigate(url) {
        Loading.show('Navegando...');
        window.location.href = url;
    }

    focusSearch() {
        const searchInputs = [
            'input[type="search"]',
            'input[placeholder*="buscar" i]',
            'input[placeholder*="search" i]',
            'input[name="buscar"]',
            '#search',
            '.search-input',
            '.form-control[placeholder*="Buscar" i]'
        ];

        for (const selector of searchInputs) {
            const input = document.querySelector(selector);
            if (input) {
                input.focus();
                input.select();
                return;
            }
        }
        
        // Solo mostrar mensaje si no está en una página con búsqueda
        if (document.querySelector('table') && typeof Alerts !== 'undefined') {
            Alerts.info('No hay campo de búsqueda en esta página');
        }
    }

    closeModal() {
        const modal = document.querySelector('.modal.show');
        if (modal) {
            const modalInstance = bootstrap.Modal.getInstance(modal);
            if (modalInstance) {
                modalInstance.hide();
            }
        }
    }

    submitForm() {
        const form = document.querySelector('form:not([data-no-shortcut])');
        if (form) {
            const submitButton = form.querySelector('button[type="submit"], input[type="submit"]');
            if (submitButton && !submitButton.disabled) {
                submitButton.click();
            }
        }
    }

    refreshData() {
        Loading.show('Actualizando datos...');
        location.reload();
    }

    generateBackup() {
        const backupButton = document.querySelector('[data-action="backup"]');
        if (backupButton) {
            backupButton.click();
        } else {
            if (typeof Alerts !== 'undefined') {
                Alerts.info('Función de respaldo no disponible en esta página');
            }
        }
    }

    printPage() {
        window.print();
    }

    // Navegación por tablas
    navigateTable(direction) {
        const table = document.querySelector('table tbody');
        if (!table) return;

        const rows = Array.from(table.querySelectorAll('tr'));
        const currentRow = table.querySelector('tr.selected, tr.active');
        
        let newIndex = 0;
        if (currentRow) {
            const currentIndex = rows.indexOf(currentRow);
            newIndex = direction === 'down' ? 
                Math.min(currentIndex + 1, rows.length - 1) :
                Math.max(currentIndex - 1, 0);
        }

        // Limpiar selección anterior
        rows.forEach(row => row.classList.remove('selected', 'active'));
        
        // Seleccionar nueva fila
        if (rows[newIndex]) {
            rows[newIndex].classList.add('selected');
            rows[newIndex].scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
    }

    selectTableRow() {
        const selectedRow = document.querySelector('tr.selected');
        if (selectedRow) {
            const link = selectedRow.querySelector('a');
            if (link) {
                link.click();
            }
        }
    }

    focusField(fieldName) {
        const field = document.querySelector(`input[name="${fieldName}"], #${fieldName}`);
        if (field) {
            field.focus();
            field.select();
        }
    }

    quickAction(action) {
        switch (action) {
            case 'dashboard':
                this.showQuickStats();
                break;
            case 'search-client':
                this.showClientSearch();
                break;
            case 'new-loan':
                this.showQuickLoan();
                break;
        }
    }

    showQuickStats() {
        // Crear modal rápido con estadísticas
        const statsModal = document.createElement('div');
        statsModal.innerHTML = `
            <div class="quick-stats-overlay">
                <div class="quick-stats-content">
                    <h5>📊 Estadísticas Rápidas</h5>
                    <div id="quick-stats-data">Cargando...</div>
                    <small>Se cierra automáticamente</small>
                </div>
            </div>
        `;
        document.body.appendChild(statsModal);

        // Cargar datos via fetch si están disponibles
        this.loadQuickStats();

        setTimeout(() => {
            if (statsModal.parentNode) {
                statsModal.remove();
            }
        }, 5000);
    }

    async loadQuickStats() {
        try {
            const response = await fetch('/api/dashboard-stats');
            if (response.ok) {
                const stats = await response.json();
                const statsContainer = document.getElementById('quick-stats-data');
                if (statsContainer) {
                    statsContainer.innerHTML = `
                        <div class="row text-center">
                            <div class="col-3">
                                <div class="h4 text-primary">${stats.prestamos_activos || 0}</div>
                                <small>Préstamos Activos</small>
                            </div>
                            <div class="col-3">
                                <div class="h4 text-success">$${(stats.total_cartera || 0).toLocaleString()}</div>
                                <small>Total Cartera</small>
                            </div>
                            <div class="col-3">
                                <div class="h4 text-warning">${stats.vencidos || 0}</div>
                                <small>Vencidos</small>
                            </div>
                            <div class="col-3">
                                <div class="h4 text-info">${stats.total_clientes || 0}</div>
                                <small>Clientes</small>
                            </div>
                        </div>
                    `;
                }
            } else {
                throw new Error('No se pudieron cargar las estadísticas');
            }
        } catch (error) {
            const statsContainer = document.getElementById('quick-stats-data');
            if (statsContainer) {
                statsContainer.innerHTML = `
                    <div class="text-center text-muted">
                        <p>📊 Estadísticas no disponibles</p>
                        <small>Error al cargar datos del servidor</small>
                    </div>
                `;
            }
        }
    }

    showClientSearch() {
        const searchModal = document.createElement('div');
        searchModal.innerHTML = `
            <div class="quick-search-overlay" id="client-search-modal">
                <div class="quick-search-content">
                    <h5>🔍 Buscar Cliente</h5>
                    <input type="text" class="form-control mb-3" placeholder="Buscar cliente por nombre..." id="quick-client-search">
                    <div id="quick-search-results"></div>
                    <div class="mt-2">
                        <button class="btn btn-sm btn-secondary" onclick="document.getElementById('client-search-modal').remove()">Cerrar</button>
                        <button class="btn btn-sm btn-primary ms-2" onclick="window.location.href='/clientes'">Ver Todos</button>
                    </div>
                </div>
            </div>
        `;
        document.body.appendChild(searchModal);

        const searchInput = document.getElementById('quick-client-search');
        searchInput.focus();

        let searchTimeout;
        searchInput.addEventListener('input', (e) => {
            clearTimeout(searchTimeout);
            searchTimeout = setTimeout(() => {
                if (e.target.value.length >= 2) {
                    this.searchClients(e.target.value);
                } else {
                    document.getElementById('quick-search-results').innerHTML = '';
                }
            }, 300);
        });

        // Auto cerrar después de 15 segundos
        setTimeout(() => {
            if (searchModal.parentNode) {
                searchModal.remove();
            }
        }, 15000);
    }

    async searchClients(query) {
        const resultsContainer = document.getElementById('quick-search-results');
        resultsContainer.innerHTML = `<div class="text-center text-muted"><div class="spinner-border spinner-border-sm me-2"></div>Buscando...</div>`;
        
        try {
            const response = await fetch(`/api/search/clientes?q=${encodeURIComponent(query)}`);
            if (response.ok) {
                const results = await response.json();
                if (results.length > 0) {
                    resultsContainer.innerHTML = results.map(client => `
                        <div class="search-result-item" onclick="window.location.href='/clientes'">
                            <strong>${client.nombre}</strong><br>
                            <small class="text-muted">ID: ${client.id}</small>
                        </div>
                    `).join('');
                } else {
                    resultsContainer.innerHTML = `
                        <div class="text-center text-muted">
                            <p>No se encontraron clientes</p>
                            <small>Intenta con otro término de búsqueda</small>
                        </div>
                    `;
                }
            } else {
                throw new Error('Error en la búsqueda');
            }
        } catch (error) {
            resultsContainer.innerHTML = `
                <div class="text-center text-muted">
                    <p>⚠️ Error en la búsqueda</p>
                    <small>Verifica tu conexión e intenta de nuevo</small>
                </div>
            `;
        }
    }

    showQuickLoan() {
        Loading.show('Abriendo formulario de préstamo...');
        this.navigate('/nuevo');
    }

    showShortcutFeedback(keys) {
        const feedback = document.createElement('div');
        feedback.className = 'shortcut-feedback';
        feedback.textContent = keys;
        document.body.appendChild(feedback);

        setTimeout(() => {
            feedback.classList.add('show');
        }, 10);

        setTimeout(() => {
            feedback.remove();
        }, 1500);
    }

    createHelpModal() {
        const helpModal = document.createElement('div');
        helpModal.innerHTML = `
            <div class="shortcuts-help-overlay" id="shortcuts-help" style="display: none;">
                <div class="shortcuts-help-content">
                    <div class="shortcuts-header">
                        <h4>⌨️ Atajos de Teclado</h4>
                        <button class="btn-close" id="shortcuts-close-btn">✕</button>
                    </div>
                    <div class="shortcuts-body">
                        ${this.generateHelpContent()}
                    </div>
                    <div class="shortcuts-footer">
                        <small>Presiona <kbd>Ctrl</kbd> + <kbd>/</kbd> para mostrar/ocultar esta ayuda</small>
                    </div>
                </div>
            </div>
        `;
        document.body.appendChild(helpModal);
        
        // Agregar event listener para el botón de cerrar
        const closeBtn = document.getElementById('shortcuts-close-btn');
        const helpOverlay = document.getElementById('shortcuts-help');
        
        if (closeBtn && helpOverlay) {
            closeBtn.addEventListener('click', () => {
                helpOverlay.style.display = 'none';
            });
            
            // Cerrar haciendo clic fuera del modal
            helpOverlay.addEventListener('click', (e) => {
                if (e.target === helpOverlay) {
                    helpOverlay.style.display = 'none';
                }
            });
        }
    }

    generateHelpContent() {
        const categories = {
            'Navegación': [
                'alt+d', 'alt+p', 'alt+a', 'alt+c', 'alt+r', 'alt+s'
            ],
            'Acciones': [
                'alt+f', 'ctrl+enter', 'ctrl+/'
            ],
            'Navegación por Tablas': [
                'j', 'k', 'enter'
            ],
            'Acciones Rápidas': [
                'alt+1', 'alt+2'
            ]
        };

        let html = '';
        for (const [category, shortcuts] of Object.entries(categories)) {
            html += `<div class="shortcut-category">
                <h6>${category}</h6>
                <div class="shortcut-list">`;
            
            shortcuts.forEach(shortcut => {
                const config = this.shortcuts.get(this.normalizeKeys(shortcut));
                if (config) {
                    html += `
                        <div class="shortcut-item">
                            <kbd>${config.keys}</kbd>
                            <span>${config.description}</span>
                        </div>
                    `;
                }
            });
            
            html += '</div></div>';
        }

        return html;
    }

    showHelp() {
        const helpModal = document.getElementById('shortcuts-help');
        if (helpModal) {
            helpModal.style.display = helpModal.style.display === 'none' ? 'flex' : 'none';
        }
    }

    enable() {
        this.isEnabled = true;
    }

    disable() {
        this.isEnabled = false;
    }
}

// Inicializar sistema de shortcuts
const keyboardShortcuts = new KeyboardShortcuts();

// API global
window.Shortcuts = {
    add: (keys, action, description) => keyboardShortcuts.addShortcut(keys, action, description),
    enable: () => keyboardShortcuts.enable(),
    disable: () => keyboardShortcuts.disable(),
    showHelp: () => keyboardShortcuts.showHelp()
};

// Estilos CSS para shortcuts
const shortcutStyles = `
<style>
.shortcut-feedback {
    position: fixed;
    top: 20px;
    right: 20px;
    background: var(--color-primario);
    color: white;
    padding: 8px 16px;
    border-radius: 20px;
    font-size: 0.8rem;
    font-weight: bold;
    z-index: 10002;
    opacity: 0;
    transform: translateY(-10px);
    transition: all 0.3s ease;
}

.shortcut-feedback.show {
    opacity: 1;
    transform: translateY(0);
}

.shortcuts-help-overlay {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    background: rgba(0, 0, 0, 0.8);
    z-index: 10003;
    display: flex;
    align-items: center;
    justify-content: center;
    backdrop-filter: blur(3px);
}

.shortcuts-help-content {
    background: white;
    border-radius: 12px;
    max-width: 600px;
    max-height: 80vh;
    overflow-y: auto;
    box-shadow: 0 20px 40px rgba(0, 0, 0, 0.3);
}

.shortcuts-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 1rem 1.5rem;
    border-bottom: 1px solid #dee2e6;
    background: #f8f9fa;
}

.shortcuts-header .btn-close {
    background: none;
    border: none;
    font-size: 1.5rem;
    font-weight: bold;
    cursor: pointer;
    color: #6c757d;
    padding: 0.3rem 0.6rem;
    border-radius: 6px;
    transition: all 0.2s ease;
    line-height: 1;
    min-width: 32px;
    min-height: 32px;
    display: flex;
    align-items: center;
    justify-content: center;
}

.shortcuts-header .btn-close:hover {
    background: #e9ecef;
    color: #495057;
    transform: scale(1.1);
}

.shortcuts-header .btn-close:active {
    transform: scale(0.95);
    background: #dee2e6;
}

.shortcuts-body {
    padding: 1rem 1.5rem;
    max-height: 400px;
    overflow-y: auto;
}

.shortcuts-footer {
    padding: 1rem 1.5rem;
    border-top: 1px solid #dee2e6;
    background: #f8f9fa;
    text-align: center;
}

.shortcut-category {
    margin-bottom: 1.5rem;
}

.shortcut-category h6 {
    color: var(--color-primario);
    margin-bottom: 0.5rem;
    font-weight: 600;
}

.shortcut-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0.5rem 0;
    border-bottom: 1px solid #f0f0f0;
}

.shortcut-item:last-child {
    border-bottom: none;
}

kbd {
    background: var(--color-gris-claro);
    border: 1px solid #ccc;
    border-radius: 3px;
    padding: 2px 6px;
    font-size: 0.8rem;
    font-family: monospace;
    margin: 0 2px;
}

.quick-stats-overlay, .quick-search-overlay {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    background: rgba(0, 0, 0, 0.7);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 10001;
}

.quick-stats-content, .quick-search-content {
    background: white;
    padding: 2rem;
    border-radius: 12px;
    min-width: 400px;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.3);
    animation: scaleIn 0.3s ease;
}

.search-result-item {
    padding: 0.5rem;
    border: 1px solid #dee2e6;
    border-radius: 6px;
    margin-top: 0.5rem;
    cursor: pointer;
    transition: background 0.2s ease;
}

.search-result-item:hover {
    background: var(--color-gris-muy-claro);
}

tr.selected {
    background-color: var(--color-primario) !important;
    color: white;
}

tr.selected td {
    color: white !important;
}
</style>
`;

document.head.insertAdjacentHTML('beforeend', shortcutStyles);