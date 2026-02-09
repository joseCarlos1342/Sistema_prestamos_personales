/**
 * ============================================================================
 * KEYBOARD SHORTCUTS MANAGER - COMPREHENSIVE NAVIGATION SYSTEM
 * ============================================================================
 *
 * Keyboard shortcuts and navigation system for loan management application
 * Integrated with design system, accessibility, and performance optimization
 * WCAG 2.2 AA compliant with comprehensive keyboard navigation
 */

// Debug mode - set to false in production to disable console logs
const KEYBOARD_SHORTCUTS_DEBUG = false;

// Helper function for conditional logging
const _log = (...args) => { if (KEYBOARD_SHORTCUTS_DEBUG) console.log(...args); };
const _warn = (...args) => { if (KEYBOARD_SHORTCUTS_DEBUG) console.warn(...args); };

// Prevenir declaración duplicada - verificar instancia en lugar de clase
if (typeof window.keyboardShortcuts !== 'undefined') {
    _warn('⚠️ KeyboardShortcuts already loaded, skipping duplicate initialization...');
} else {

    class KeyboardShortcuts {
        constructor() {
            this.shortcuts = new Map();
            this.isEnabled = true;
            this.modal = null;
            this.debounceTimeout = null;
            this.lastAction = null;
            this.accessibility = {
                announcer: null,
                focusHistory: []
            };

            // Detectar si es dispositivo móvil
            this.isMobile = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini|Mobile|mobile|CriOS/i.test(navigator.userAgent) ||
                ('ontouchstart' in window) ||
                (navigator.maxTouchPoints > 0) ||
                window.innerWidth <= 768;

            if (this.isMobile) {
                _log('📱 Mobile device detected - keyboard shortcuts disabled');
                this.isEnabled = false;
            } else {
                this.init();
            }
        }

        init() {
            this.createAccessibilityAnnouncer();
            this.setupDefaultShortcuts();
            this.attachEventListeners();
            this.setupAriaLabels();
            this.logInitialization();
        }

        setupDefaultShortcuts() {
            // PRIMARY NAVIGATION (Alt key to avoid browser conflicts)
            this.addShortcut('alt+d', () => this.navigate('/dashboard_unificado'), 'Go to Dashboard');
            this.addShortcut('alt+p', () => this.navigate('/nuevo'), 'New Loan');
            this.addShortcut('alt+a', () => this.navigate('/abonar'), 'Record Payment');
            this.addShortcut('alt+c', () => this.navigate('/clientes'), 'Client Management');
            this.addShortcut('alt+l', () => this.navigate('/alertas'), 'View Alerts (was Alt+R)');
            this.addShortcut('alt+s', () => this.navigate('/simulador'), 'Loan Simulator');

            // QUICK ACTIONS
            this.addShortcut('alt+f', () => this.focusSearch(), 'Focus Search');
            this.addShortcut('ctrl+enter', () => this.submitForm(), 'Submit Form');
            this.addShortcut('ctrl+/', () => this.showHelp(), 'Show Help');
            this.addShortcut('ctrl+shift+/', () => this.showHelp(), 'Show Help (Alternative)');
            this.addShortcut('escape', () => this.handleEscape(), 'Close Modal/Dialog');

            // SPECIAL FUNCTIONS
            this.addShortcut('f5', () => this.refreshData(), 'Refresh Data');
            this.addShortcut('ctrl+shift+p', () => this.printPage(), 'Print Page');
            this.addShortcut('alt+home', () => this.navigate('/'), 'Go to Home');
            this.addShortcut('alt+shift+l', () => this.toggleTheme(), 'Toggle Theme (Light/Dark)');

            // TABLE NAVIGATION
            this.addShortcut('j', () => this.navigateTable('down'), 'Next table row');
            this.addShortcut('k', () => this.navigateTable('up'), 'Previous table row');
            this.addShortcut('enter', () => this.selectTableRow(), 'Select table row');
            this.addShortcut('home', () => this.navigateTable('first'), 'First table row');
            this.addShortcut('end', () => this.navigateTable('last'), 'Last table row');
        }

        addShortcut(keys, action, description) {
            const normalizedKeys = this.normalizeKeys(keys);
            this.shortcuts.set(normalizedKeys, {
                action,
                description,
                keys: keys.toUpperCase(),
                originalKeys: keys
            });
        }

        normalizeKeys(keys) {
            const keyParts = keys.toLowerCase()
                .replace(/\s+/g, '')
                .replace('/', 'slash')  // Normalizar slash para evitar problemas
                .split('+');

            // Usar el mismo orden que getKeysFromEvent: ctrl, alt, shift, luego tecla
            const sortedKeys = [];
            if (keyParts.includes('ctrl')) sortedKeys.push('ctrl');
            if (keyParts.includes('alt')) sortedKeys.push('alt');
            if (keyParts.includes('shift')) sortedKeys.push('shift');

            // Agregar teclas que no sean modificadores al final
            const nonModifiers = keyParts.filter(k => !['ctrl', 'alt', 'shift'].includes(k));
            sortedKeys.push(...nonModifiers);

            return sortedKeys.join('+');
        }

        attachEventListeners() {
            document.addEventListener('keydown', (e) => {
                // Verificaciones más robustas
                if (!this.isEnabled) {
                    _log('⌨️ Shortcuts disabled, skipping...');
                    return;
                }

                // No interceptar solo si REALMENTE está escribiendo
                const isTypingCheck = this.isTyping(e.target);
                if (isTypingCheck) {
                    _log('⌨️ User is actively typing, skipping shortcut detection');
                    return;
                }

                // Solo verificar modales críticos (no todos)
                const criticalModals = document.querySelectorAll('.modal.show[data-bs-backdrop="static"], .swal2-container');
                if (criticalModals.length > 0) {
                    _log('⌨️ Critical modal open, skipping shortcuts');
                    return;
                }

                const keys = this.getKeysFromEvent(e);
                _log(`⌨️ Key combination detected: ${keys}`);

                const shortcut = this.shortcuts.get(keys);

                if (shortcut) {
                    _log(`⌨️ Shortcut found: ${shortcut.keys} - ${shortcut.description}`);

                    // Prevenir el comportamiento por defecto del navegador
                    e.preventDefault();
                    e.stopPropagation();

                    try {
                        // Prevent rapid successive actions (reducido de 500ms a 200ms)
                        if (this.lastAction === shortcut.keys && Date.now() - (this.lastActionTime || 0) < 200) {
                            _log('⌨️ Shortcut debounced, skipping execution');
                            return;
                        }

                        _log(`⌨️ Executing shortcut: ${shortcut.keys}`);
                        this.announceAction(shortcut.description);

                        this.lastAction = shortcut.keys;
                        this.lastActionTime = Date.now();

                        // Ejecutar la acción en el próximo tick para evitar conflictos
                        setTimeout(() => {
                            shortcut.action();
                        }, 0);

                        // Show visual feedback on main pages
                        if (this.shouldShowFeedback()) {
                            this.showShortcutFeedback(shortcut.keys);
                        }

                    } catch (error) {
                        console.error('❌ Error executing shortcut:', error);
                        this.announceError('Shortcut execution failed');

                        if (typeof Alerts !== 'undefined' && Alerts.error) {
                            Alerts.error('Error executing keyboard shortcut');
                        }
                    }
                } else {
                    _log(`⌨️ No shortcut found for: ${keys}`);
                }
            }, true); // Usar capture phase para mayor prioridad

            // Deshabilitar shortcuts solo para modales críticos
            document.addEventListener('show.bs.modal', (e) => {
                const modal = e.target;
                if (modal.hasAttribute('data-bs-backdrop') && modal.getAttribute('data-bs-backdrop') === 'static') {
                    _log('⌨️ Critical modal opening, disabling shortcuts');
                    this.isEnabled = false;
                }
            });

            document.addEventListener('hidden.bs.modal', (e) => {
                const modal = e.target;
                if (modal.hasAttribute('data-bs-backdrop') && modal.getAttribute('data-bs-backdrop') === 'static') {
                    _log('⌨️ Critical modal closed, enabling shortcuts');
                    this.isEnabled = true;
                }
            });

            // Re-habilitar shortcuts cuando se cierra cualquier modal crítico
            document.addEventListener('click', (e) => {
                if (e.target.classList.contains('modal') || e.target.classList.contains('modal-backdrop')) {
                    setTimeout(() => {
                        const openModals = document.querySelectorAll('.modal.show');
                        if (openModals.length === 0) {
                            _log('⌨️ No modals open, ensuring shortcuts are enabled');
                            this.isEnabled = true;
                        }
                    }, 100);
                }
            });
        }

        getKeysFromEvent(e) {
            const keys = [];

            if (e.ctrlKey || e.metaKey) keys.push('ctrl');
            if (e.altKey) keys.push('alt');
            if (e.shiftKey) keys.push('shift');

            let key = e.key.toLowerCase();

            // Normalizar teclas especiales
            const keyMap = {
                ' ': 'space',
                '/': 'slash',
                '\\': 'backslash',
                '`': 'backtick',
                '~': 'tilde',
                '!': 'exclamation',
                '@': 'at',
                '#': 'hash',
                '$': 'dollar',
                '%': 'percent',
                '^': 'caret',
                '&': 'ampersand',
                '*': 'asterisk',
                '(': 'leftparen',
                ')': 'rightparen',
                '-': 'minus',
                '_': 'underscore',
                '=': 'equals',
                '+': 'plus',
                '[': 'leftbracket',
                ']': 'rightbracket',
                '{': 'leftbrace',
                '}': 'rightbrace',
                ';': 'semicolon',
                ':': 'colon',
                "'": 'apostrophe',
                '"': 'quote',
                ',': 'comma',
                '.': 'period',
                '<': 'less',
                '>': 'greater',
                '?': 'question'
            };

            if (keyMap[key]) {
                key = keyMap[key];
            }

            // Solo agregar la tecla si no es un modificador
            if (!['control', 'alt', 'shift', 'meta'].includes(key)) {
                keys.push(key);
            }

            // Ordenar modificadores de forma consistente: ctrl, alt, shift, luego tecla
            const sortedKeys = [];
            if (keys.includes('ctrl')) sortedKeys.push('ctrl');
            if (keys.includes('alt')) sortedKeys.push('alt');
            if (keys.includes('shift')) sortedKeys.push('shift');

            // Agregar teclas que no sean modificadores al final
            const nonModifiers = keys.filter(k => !['ctrl', 'alt', 'shift'].includes(k));
            sortedKeys.push(...nonModifiers);

            return sortedKeys.join('+');
        }

        isTyping(element) {
            // Solo bloquear si REALMENTE está escribiendo
            if (!element) {
                _log('⌨️ No target element, allowing shortcuts');
                return false;
            }

            // Lista específica de elementos donde NO interceptar teclas
            const typingElements = ['INPUT', 'TEXTAREA'];
            const editableTypes = ['text', 'password', 'email', 'number', 'search', 'tel', 'url'];

            // Verificar inputs activos y enfocados
            if (typingElements.includes(element.tagName)) {
                if (element.tagName === 'INPUT') {
                    const inputType = (element.type || 'text').toLowerCase();
                    const isEditableType = editableTypes.includes(inputType);
                    const isFocused = document.activeElement === element;

                    _log(`⌨️ Input check: type=${inputType}, editable=${isEditableType}, focused=${isFocused}`);
                    return isEditableType && isFocused;
                }

                // TEXTAREA siempre bloquea si está enfocado
                const isFocused = document.activeElement === element;
                _log(`⌨️ Textarea check: focused=${isFocused}`);
                return isFocused;
            }

            // Verificar contenido editable solo si está enfocado
            if ((element.contentEditable === 'true' || element.isContentEditable) && document.activeElement === element) {
                _log('⌨️ ContentEditable element focused, blocking shortcuts');
                return true;
            }

            // Verificar si el elemento activo está dentro de un contenedor editable
            const activeElement = document.activeElement;
            if (activeElement && activeElement.closest('[contenteditable="true"]')) {
                _log('⌨️ Active element inside contenteditable, blocking shortcuts');
                return true;
            }

            // Verificar role="textbox" solo si está enfocado
            if (element.getAttribute('role') === 'textbox' && document.activeElement === element) {
                _log('⌨️ Textbox role focused, blocking shortcuts');
                return true;
            }

            _log(`⌨️ Element ${element.tagName} not blocking shortcuts`);
            return false;
        }

        // Acciones de navegación
        navigate(url) {
            if (typeof Loading !== 'undefined' && Loading.show) {
                Loading.show('Navigating...', false);
            }

            // Save focus history for back navigation
            this.accessibility.focusHistory.push({
                element: document.activeElement,
                url: window.location.href,
                timestamp: Date.now()
            });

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

            // Show message only if on a page with tables but no search field
            if (document.querySelector('table')) {
                this.announceError('No search field found on this page');

                if (typeof Alerts !== 'undefined' && Alerts.info) {
                    Alerts.info('No search field found on this page');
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
            if (typeof Loading !== 'undefined' && Loading.show) {
                Loading.show('Refreshing data...', false);
            }

            this.announceAction('Refreshing page data');
            location.reload();
        }

        printPage() {
            window.print();
        }

        toggleTheme() {
            try {
                // Usar la misma lógica que base.html para consistencia
                const root = document.documentElement;

                // Obtener tema actual (igual que getInitialTheme en base.html)
                let currentTheme;
                try {
                    currentTheme = localStorage.getItem('theme-preference') || root.getAttribute('data-theme') || 'light';
                } catch (e) {
                    currentTheme = root.getAttribute('data-theme') || 'light';
                }

                // Alternar tema
                const newTheme = currentTheme === 'light' ? 'dark' : 'light';

                // Aplicar tema (igual que en base.html)
                root.setAttribute('data-theme', newTheme);

                // Manejar clase dark-theme para compatibilidad
                if (newTheme === 'dark') {
                    root.classList.add('dark-theme');
                } else {
                    root.classList.remove('dark-theme');
                }

                // Guardar preferencia en localStorage (igual que base.html)
                try {
                    localStorage.setItem('theme-preference', newTheme);
                } catch (e) {
                    _warn('Could not save theme preference to localStorage:', e);
                }

                // Anunciar cambio para accesibilidad
                this.announceAction(`Theme switched to ${newTheme} mode`);

                _log(`🎨 Theme toggled: ${currentTheme} → ${newTheme}`);

            } catch (error) {
                console.error('Error toggling theme:', error);
                this.announceError('Could not change theme');
            }
        }

        // TABLE NAVIGATION
        navigateTable(direction) {
            const table = document.querySelector('table tbody');
            if (!table) {
                this.announceError('No table found on this page');
                return;
            }

            const rows = Array.from(table.querySelectorAll('tr:not(.d-none):not([style*="display: none"])'));
            if (rows.length === 0) {
                this.announceError('No visible table rows found');
                return;
            }

            const currentRow = table.querySelector('tr.selected, tr.active');
            let newIndex = 0;

            if (currentRow) {
                const currentIndex = rows.indexOf(currentRow);
                switch (direction) {
                    case 'down':
                        newIndex = Math.min(currentIndex + 1, rows.length - 1);
                        break;
                    case 'up':
                        newIndex = Math.max(currentIndex - 1, 0);
                        break;
                    case 'first':
                        newIndex = 0;
                        break;
                    case 'last':
                        newIndex = rows.length - 1;
                        break;
                    default:
                        newIndex = currentIndex;
                }
            }

            // Clear previous selection
            rows.forEach(row => {
                row.classList.remove('selected', 'active');
                row.removeAttribute('aria-selected');
            });

            // Select new row
            if (rows[newIndex]) {
                const newRow = rows[newIndex];
                newRow.classList.add('selected');
                newRow.setAttribute('aria-selected', 'true');
                newRow.scrollIntoView({ behavior: 'smooth', block: 'nearest' });

                // Announce row selection
                const rowText = newRow.textContent.trim().replace(/\s+/g, ' ');
                const rowNumber = newIndex + 1;
                this.announceAction(`Row ${rowNumber} of ${rows.length} selected: ${rowText.substring(0, 100)}`);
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

        handleEscape() {
            // Manejar escape para cerrar modales y overlays
            const helpModal = document.getElementById('shortcuts-help');
            if (helpModal && (helpModal.style.display === 'flex' || window.getComputedStyle(helpModal).display === 'flex')) {
                helpModal.style.display = 'none';
                this.announceAction('Help panel closed');
                return;
            }

            // Cerrar otros modales
            const visibleModals = document.querySelectorAll('.modal.show, [id*="modal"][style*="flex"], [class*="overlay"][style*="flex"]');
            if (visibleModals.length > 0) {
                visibleModals.forEach(modal => {
                    if (modal.style.display === 'flex') {
                        modal.style.display = 'none';
                    }
                    modal.classList.remove('show');
                });
                this.announceAction('Modal closed');
            }

            // Limpiar selecciones de tabla
            const selectedRows = document.querySelectorAll('tr.selected, tr.active');
            if (selectedRows.length > 0) {
                selectedRows.forEach(row => {
                    row.classList.remove('selected', 'active');
                    row.removeAttribute('aria-selected');
                });
                this.announceAction('Table selection cleared');
            }
        }

        escapeHtml(text) {
            if (text === null || text === undefined) return '';
            const div = document.createElement('div');
            div.textContent = text;
            // nosemgrep: javascript.browser.security.improper-innerhtml
            return div.innerHTML;
        }

        generateHelpContent(colors = null) {
            // Si no se pasan colores, usar los del tema claro por defecto
            if (!colors) {
                colors = {
                    background: '#ffffff',
                    text: '#2c3e50',
                    textSecondary: '#6c757d',
                    border: '#e0e0e0',
                    headerBg: '#f8f9fa',
                    itemBg: '#f8f9fa',
                    itemHover: '#e9ecef',
                    primary: '#007bff',
                    kbd: '#2c3e50'
                };
            }

            const categories = {
                'Navegación Principal': [
                    'alt+d', 'alt+p', 'alt+a', 'alt+c', 'alt+l', 'alt+s'
                ],
                'Acciones Básicas': [
                    'alt+f', 'ctrl+enter', 'ctrl+/', 'escape'
                ],
                'Navegación por Tablas': [
                    'j', 'k', 'enter', 'home', 'end'
                ],
                'Funciones Especiales': [
                    'f5', 'ctrl+shift+p', 'alt+home', 'alt+shift+l'
                ]
            };

            let html = '';
            for (const [category, shortcuts] of Object.entries(categories)) {
                html += `
                <div style="margin-bottom: 24px;">
                    <h6 style="
                        color: ${colors.primary};
                        font-size: 1rem;
                        font-weight: 600;
                        margin-bottom: 12px;
                        padding-bottom: 6px;
                        border-bottom: 2px solid ${colors.primary};
                        display: inline-block;
                    ">${category}</h6>
                    <div style="display: grid; gap: 8px;">`;

                shortcuts.forEach(shortcut => {
                    const config = this.shortcuts.get(this.normalizeKeys(shortcut));
                    if (config) {
                        html += `
                        <div style="
                            display: flex;
                            justify-content: space-between;
                            align-items: center;
                            padding: 12px 16px;
                            background: ${colors.itemBg};
                            border-radius: 8px;
                            border: 1px solid ${colors.border};
                            transition: all 0.2s ease;
                        "
                        onmouseover="this.style.backgroundColor='${colors.itemHover}'"
                        onmouseout="this.style.backgroundColor='${colors.itemBg}'">
                            <span style="color: ${colors.textSecondary}; font-size: 0.9rem; flex: 1;">${this.escapeHtml(config.description)}</span>
                            <kbd style="
                                background: ${colors.kbd};
                                color: ${colors.kbd === '#007bff' ? 'white' : 'white'};
                                padding: 4px 8px;
                                border-radius: 6px;
                                font-family: 'Courier New', monospace;
                                font-size: 0.875rem;
                                font-weight: 600;
                                margin-left: 12px;
                                min-width: 60px;
                                text-align: center;
                            ">${this.escapeHtml(config.keys)}</kbd>
                        </div>
                    `;
                    }
                });

                html += '</div></div>';
            }

            return html;
        }

        showHelp() {
            _log('⌨️ showHelp() called');

            // En móviles, mostrar mensaje alternativo
            if (this.isMobile) {
                if (typeof Alerts !== 'undefined' && Alerts.info) {
                    Alerts.info('📱 Los atajos de teclado no están disponibles en dispositivos móviles. Usa el menú de navegación para acceder a las funciones.', 5000);
                } else {
                    alert('📱 Los atajos de teclado no están disponibles en dispositivos móviles.\n\nUsa el menú de navegación para acceder a las funciones.');
                }
                return;
            }

            // Remover modal existente si hay uno
            const existingModal = document.getElementById('shortcuts-help');
            if (existingModal) {
                existingModal.remove();
                _log('⌨️ Removed existing modal');
            }

            // Detectar tema actual
            const isDarkMode = document.documentElement.getAttribute('data-theme') === 'dark' ||
                document.documentElement.classList.contains('dark-theme');

            // Colores basados en el tema
            const colors = isDarkMode ? {
                background: '#1e1e1e',
                text: '#ffffff',
                textSecondary: '#b3b3b3',
                border: '#333333',
                headerBg: '#2a2a2a',
                itemBg: '#2a2a2a',
                itemHover: '#353535',
                primary: '#007bff',
                kbd: '#007bff'
            } : {
                background: '#ffffff',
                text: '#2c3e50',
                textSecondary: '#6c757d',
                border: '#e0e0e0',
                headerBg: '#f8f9fa',
                itemBg: '#f8f9fa',
                itemHover: '#e9ecef',
                primary: '#007bff',
                kbd: '#2c3e50'
            };

            // Crear modal desde cero cada vez
            const helpModal = document.createElement('div');
            helpModal.id = 'shortcuts-help';
            helpModal.style.cssText = `
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0, 0, 0, 0.8);
            backdrop-filter: blur(4px);
            z-index: 10000;
            display: flex;
            align-items: center;
            justify-content: center;
            animation: fadeIn 0.2s ease-out;
        `;

            // nosemgrep: javascript.browser.security.improper-innerhtml
            helpModal.innerHTML = `
            <div style="
                background: ${colors.background};
                color: ${colors.text};
                border-radius: 12px;
                max-width: 600px;
                width: 90vw;
                max-height: 80vh;
                overflow: hidden;
                position: relative;
                border: 1px solid ${colors.border};
                box-shadow: 0 20px 40px rgba(0, 0, 0, 0.15);
            ">
                <div style="
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                    padding: 20px 24px;
                    background: ${colors.headerBg};
                    border-bottom: 1px solid ${colors.border};
                ">
                    <h4 style="margin: 0; color: ${colors.text}; font-size: 1.25rem; font-weight: 600;">
                        ⌨️ Atajos de Teclado
                    </h4>
                    <button id="shortcuts-close-btn" style="
                        background: none;
                        border: none;
                        font-size: 1.5rem;
                        cursor: pointer;
                        padding: 4px 8px;
                        border-radius: 6px;
                        color: ${colors.textSecondary};
                        transition: all 0.2s ease;
                    "
                    onmouseover="this.style.backgroundColor='${colors.itemHover}'; this.style.color='${colors.text}'"
                    onmouseout="this.style.backgroundColor='transparent'; this.style.color='${colors.textSecondary}'">✕</button>
                </div>
                <div style="
                    padding: 24px;
                    max-height: 50vh;
                    overflow-y: auto;
                ">
                    ${this.generateHelpContent(colors)}
                </div>
                <div style="
                    padding: 16px 24px;
                    background: ${colors.headerBg};
                    border-top: 1px solid ${colors.border};
                    text-align: center;
                ">
                    <small style="color: ${colors.textSecondary}; font-size: 0.8rem;">
                        Presiona <strong style="color: ${colors.text};">Ctrl + /</strong> para mostrar/ocultar esta ayuda
                    </small>
                </div>
            </div>
        `;

            document.body.appendChild(helpModal);
            _log('⌨️ Help modal created and added to DOM');

            // Event listeners
            const closeBtn = helpModal.querySelector('#shortcuts-close-btn');
            if (closeBtn) {
                closeBtn.addEventListener('click', () => {
                    helpModal.remove();
                    _log('⌨️ Help modal closed via button');
                    this.announceAction('Help panel closed');
                });
            }

            // Cerrar haciendo clic fuera
            helpModal.addEventListener('click', (e) => {
                if (e.target === helpModal) {
                    helpModal.remove();
                    _log('⌨️ Help modal closed via outside click');
                    this.announceAction('Help panel closed');
                }
            });

            // Enfocar el botón de cerrar
            setTimeout(() => {
                if (closeBtn) {
                    closeBtn.focus();
                    _log('⌨️ Focus set on close button');
                }
            }, 100);

            this.announceAction('Help panel opened - keyboard shortcuts reference');
            _log('⌨️ Help modal shown successfully');
        }

        // ===== ACCESSIBILITY SUPPORT =====
        createAccessibilityAnnouncer() {
            if (!document.getElementById('keyboard-shortcuts-announcer')) {
                const announcer = document.createElement('div');
                announcer.id = 'keyboard-shortcuts-announcer';
                announcer.className = 'sr-only';
                announcer.setAttribute('aria-live', 'polite');
                announcer.setAttribute('aria-atomic', 'true');
                announcer.setAttribute('role', 'status');
                announcer.style.cssText = `
                position: absolute;
                width: 1px;
                height: 1px;
                padding: 0;
                margin: -1px;
                overflow: hidden;
                clip: rect(0, 0, 0, 0);
                white-space: nowrap;
                border: 0;
            `;
                document.body.appendChild(announcer);
                this.accessibility.announcer = announcer;
            }
        }

        announceAction(message) {
            if (this.accessibility.announcer) {
                this.accessibility.announcer.textContent = message;
            }
        }

        announceError(message) {
            if (this.accessibility.announcer) {
                this.accessibility.announcer.setAttribute('aria-live', 'assertive');
                this.accessibility.announcer.textContent = message;
                setTimeout(() => {
                    this.accessibility.announcer.setAttribute('aria-live', 'polite');
                }, 1000);
            }
        }

        setupAriaLabels() {
            // Add keyboard navigation hints to tables
            const tables = document.querySelectorAll('table');
            tables.forEach(table => {
                if (!table.getAttribute('aria-label')) {
                    table.setAttribute('aria-label', 'Data table. Use J/K keys to navigate rows, Enter to select');
                }
            });

            // Add navigation hints to body
            if (document.body && !document.body.getAttribute('data-keyboard-nav')) {
                document.body.setAttribute('data-keyboard-nav', 'enabled');
                document.body.setAttribute('data-keyboard-help', 'Press Ctrl+/ for keyboard shortcuts help');
            }
        }

        logInitialization() {
            _log('⌨️ Keyboard Shortcuts Manager initialized');
            _log(`   • ${this.shortcuts.size} shortcuts registered`);
            _log('   • Accessibility support enabled');
            _log('   • WCAG 2.2 AA compliant');

            // Log all registered shortcuts for debugging
            _log('📝 Registered shortcuts:');
            this.shortcuts.forEach((config, keys) => {
                _log(`   ${keys} -> ${config.description}`);
            });
        }

        shouldShowFeedback() {
            // Show feedback on main application pages
            const allowedPaths = ['/', '/dashboard_unificado', '/clientes', '/nuevo', '/abonar', '/simulador', '/alertas'];
            return allowedPaths.some(path => window.location.pathname.includes(path));
        }

        // Método para forzar re-inicialización si es necesario
        reinitialize() {
            _log('⌨️ Reinitializing keyboard shortcuts...');
            this.isEnabled = true;

            // Verificar que todos los atajos estén registrados
            _log(`⌨️ Current shortcuts registered: ${this.shortcuts.size}`);

            if (this.shortcuts.size === 0) {
                _log('⌨️ No shortcuts registered, setting up defaults...');
                this.setupDefaultShortcuts();
            }

            _log('⌨️ Reinitialization complete');
        }

        // Método público para debugging
        debug() {
            _log('⌨️ Keyboard Shortcuts Debug Info:');
            _log(`   • Mobile device: ${this.isMobile}`);
            _log(`   • Enabled: ${this.isEnabled}`);
            _log(`   • Shortcuts registered: ${this.shortcuts.size}`);
            _log(`   • Help modal exists: ${!!document.getElementById('shortcuts-help')}`);
            _log(`   • Last action: ${this.lastAction}`);
            _log(`   • Active element: ${document.activeElement?.tagName}`);
            _log(`   • Window width: ${window.innerWidth}`);
            _log(`   • Touch support: ${'ontouchstart' in window}`);
            _log(`   • Max touch points: ${navigator.maxTouchPoints}`);

            if (!this.isMobile) {
                // Mostrar todos los atajos registrados solo en desktop
                _log('   • Registered shortcuts:');
                this.shortcuts.forEach((config, keys) => {
                    _log(`     ${keys} -> ${config.description}`);
                });
            } else {
                _log('   • Shortcuts disabled on mobile device');
            }
        }
    }

    // Inicializar sistema de shortcuts
    const keyboardShortcuts = new KeyboardShortcuts();

    // Exponer globalmente para verificaciones y protección contra duplicación
    window.keyboardShortcuts = keyboardShortcuts;
    window.KeyboardShortcuts = KeyboardShortcuts;

    // API global
    window.Shortcuts = {
        add: (keys, action, description) => keyboardShortcuts.addShortcut(keys, action, description),
        enable: () => keyboardShortcuts.enable(),
        disable: () => keyboardShortcuts.disable(),
        showHelp: () => keyboardShortcuts.showHelp(),
        reinitialize: () => keyboardShortcuts.reinitialize(),
        debug: () => keyboardShortcuts.debug()
    };

    // End of keyboard-shortcuts.js

} // Fin del bloque de protección contra duplicación