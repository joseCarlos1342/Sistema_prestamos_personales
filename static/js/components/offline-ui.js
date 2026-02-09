/**
 * Offline UI Components - Sistema de Préstamos PWA
 * =================================================
 * Componentes visuales para estado offline y operaciones pendientes.
 */

const OfflineUI = (function () {
    'use strict';

    let initialized = false;
    let statusIndicator = null;
    let pendingBadge = null;
    let pendingPanel = null;

    /**
     * Escapa caracteres HTML peligrosos
     */
    function escapeHtml(text) {
        if (text === null || text === undefined) return '';
        const div = document.createElement('div');
        div.textContent = text;
        // nosemgrep: javascript.browser.security.improper-innerhtml
        return div.innerHTML;
    }

    /**
     * Inicializa los componentes de UI offline
     */
    function init() {
        if (initialized) return;

        createStatusIndicator();
        createPendingPanel();
        setupEventListeners();
        setupMobileMenuListeners();
        updateUI();

        // Intentar sincronizar inmediatamente si hay conexión al abrir la app
        if (navigator.onLine) {
            if (window.__DEBUG__) console.log('[OfflineUI] Iniciando sincronización al arranque...');
            setTimeout(triggerSync, 1000); // Pequeño delay para asegurar que todo cargó
        }

        initialized = true;
        if (window.__DEBUG__) console.log('[OfflineUI] Componentes inicializados');
    }

    /**
     * Configura listeners específicos para el menú móvil
     */
    function setupMobileMenuListeners() {
        const mobileStatusItem = document.getElementById('mobile-offline-status');
        if (mobileStatusItem) {
            mobileStatusItem.addEventListener('click', () => {
                // Si hay pendientes, abrir panel. Si no, intentar sync o nada.
                togglePendingPanel();
                // Cerrar menú móvil si se puede (depende de la implementación global del nav)
                const mobileMenu = document.querySelector('.nav-links-mobile');
                if (mobileMenu) mobileMenu.classList.remove('active');
            });
            // Hacer visible la sección
            const section = mobileStatusItem.closest('.offline-menu-section');
            if (section) section.style.display = 'block';
        }
    }

    /**
     * Crea el indicador de estado de conexión
     */
    function createStatusIndicator() {
        // Verificar si ya existe
        if (document.getElementById('offline-status-indicator')) return;

        statusIndicator = document.createElement('div');
        statusIndicator.id = 'offline-status-indicator';
        statusIndicator.className = 'offline-status-indicator';
        // nosemgrep: javascript.browser.security.improper-innerhtml
        statusIndicator.innerHTML = `
            <span class="offline-status-icon"></span>
            <span class="offline-status-text"></span>
            <button class="offline-pending-btn" id="offlinePendingBtn" title="Operaciones pendientes">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
                </svg>
                <span class="offline-pending-count" id="offlinePendingCount">0</span>
            </button>
        `;

        // Verificar si existe el contenedor del sidebar
        const sidebarContainer = document.getElementById('sidebar-offline-status-container');

        // Insertar en el sidebar si existe el contenedor
        if (sidebarContainer) {
            statusIndicator.classList.add('sidebar-mode');
            sidebarContainer.appendChild(statusIndicator);
        } else {
            // Fallback: Insertar en el body como flotante
            document.body.insertBefore(statusIndicator, document.body.firstChild);
        }

        // Event listener para abrir panel
        document.getElementById('offlinePendingBtn').addEventListener('click', togglePendingPanel);
    }

    /**
     * Crea el panel de operaciones pendientes
     */
    function createPendingPanel() {
        if (document.getElementById('offline-pending-panel')) return;

        pendingPanel = document.createElement('div');
        pendingPanel.id = 'offline-pending-panel';
        pendingPanel.className = 'offline-pending-panel hidden';
        // nosemgrep: javascript.browser.security.improper-innerhtml
        pendingPanel.innerHTML = `
            <div class="offline-panel-header">
                <h3>
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
                    </svg>
                    Operaciones Pendientes
                </h3>
                <button class="offline-panel-close" id="closePendingPanel">
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <line x1="18" y1="6" x2="6" y2="18"></line>
                        <line x1="6" y1="6" x2="18" y2="18"></line>
                    </svg>
                </button>
            </div>
            <div class="offline-panel-content" id="pendingOperationsList">
                <div class="offline-empty-state">
                    <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                        <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
                        <polyline points="22 4 12 14.01 9 11.01"/>
                    </svg>
                    <p>No hay operaciones pendientes</p>
                </div>
            </div>
            <div class="offline-panel-footer">
                <button class="offline-sync-btn" id="manualSyncBtn">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <polyline points="23 4 23 10 17 10"/>
                        <polyline points="1 20 1 14 7 14"/>
                        <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>
                    </svg>
                    Sincronizar ahora
                </button>
                <span class="offline-last-sync" id="lastSyncTime">Última sync: --</span>
            </div>
        `;

        document.body.appendChild(pendingPanel);

        // Event listeners
        document.getElementById('closePendingPanel').addEventListener('click', () => {
            pendingPanel.classList.add('hidden');
        });

        document.getElementById('manualSyncBtn').addEventListener('click', triggerSync);

        // Drag functionality
        setupPanelDrag();
    }

    /**
     * Configura el arrastre del panel
     */
    function setupPanelDrag() {
        const header = document.querySelector('.offline-panel-header');
        if (!header || !pendingPanel) return;

        let isDragging = false;
        let startX, startY, initialX, initialY;

        const startDrag = (e) => {
            // No iniciar drag si se clickea el botón de cerrar
            if (e.target.closest('.offline-panel-close')) return;

            isDragging = true;
            pendingPanel.classList.add('dragging');

            const touch = e.touches ? e.touches[0] : e;
            startX = touch.clientX;
            startY = touch.clientY;

            const rect = pendingPanel.getBoundingClientRect();
            initialX = rect.left;
            initialY = rect.top;
        };

        const doDrag = (e) => {
            if (!isDragging) return;
            e.preventDefault();

            const touch = e.touches ? e.touches[0] : e;
            const deltaX = touch.clientX - startX;
            const deltaY = touch.clientY - startY;

            let newX = initialX + deltaX;
            let newY = initialY + deltaY;

            // Limitar dentro de la ventana
            const maxX = window.innerWidth - pendingPanel.offsetWidth;
            const maxY = window.innerHeight - pendingPanel.offsetHeight;
            newX = Math.max(0, Math.min(newX, maxX));
            newY = Math.max(0, Math.min(newY, maxY));

            pendingPanel.style.left = newX + 'px';
            pendingPanel.style.top = newY + 'px';
            pendingPanel.style.right = 'auto';
            pendingPanel.style.bottom = 'auto';
        };

        const endDrag = () => {
            if (!isDragging) return;
            isDragging = false;
            pendingPanel.classList.remove('dragging');
        };

        // Mouse events
        header.addEventListener('mousedown', startDrag);
        document.addEventListener('mousemove', doDrag);
        document.addEventListener('mouseup', endDrag);

        // Touch events
        header.addEventListener('touchstart', startDrag, { passive: true });
        document.addEventListener('touchmove', doDrag, { passive: false });
        document.addEventListener('touchend', endDrag);
    }

    /**
     * Configura los event listeners
     */
    function setupEventListeners() {
        // Cambios de conexión
        window.addEventListener('online', () => {
            updateConnectionStatus(true);
            // Silencioso: Intentar sincronizar automáticamente sin molestar
            setTimeout(triggerSync, 1000);
        });

        window.addEventListener('offline', () => {
            updateConnectionStatus(false);
            // Silencioso: El indicador visual es suficiente
        });

        // Eventos del OfflineStore
        window.addEventListener('offlineOperationQueued', async (e) => {
            await updatePendingCount();
            if (window.Alerts) window.Alerts.info('Operación guardada para sincronizar');
        });

        window.addEventListener('offlineOperationSynced', async (e) => {
            await updatePendingCount();
            await refreshPendingList();
        });

        window.addEventListener('offlineOperationFailed', async (e) => {
            if (window.Alerts) window.Alerts.error(`Error al sincronizar: ${e.detail.error}`);
        });

        // Mensajes del Service Worker
        if ('serviceWorker' in navigator) {
            navigator.serviceWorker.addEventListener('message', (event) => {
                if (event.data.type === 'SYNC_SUCCESS') {
                    if (window.Alerts) window.Alerts.success('Datos sincronizados correctamente');
                    updatePendingCount();
                }
                if (event.data.type === 'SYNC_COMPLETE') {
                    updateLastSyncTime();
                    updatePendingCount();
                }
            });
        }
    }

    /**
     * Actualiza el estado de conexión en la UI (Escritorio + Móvil)
     */
    function updateConnectionStatus(isOnline) {
        // 1. Actualizar indicador flotante (Escritorio)
        if (statusIndicator) {
            const icon = statusIndicator.querySelector('.offline-status-icon');
            const text = statusIndicator.querySelector('.offline-status-text');

            if (isOnline) {
                statusIndicator.classList.remove('offline');
                statusIndicator.classList.add('online');
                // nosemgrep: javascript.browser.security.improper-innerhtml
                icon.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12.55a11 11 0 0 1 14.08 0"/><path d="M1.42 9a16 16 0 0 1 21.16 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><circle cx="12" cy="20" r="1"/></svg>`;
                text.textContent = 'Conectado';
            } else {
                statusIndicator.classList.remove('online');
                statusIndicator.classList.add('offline');
                // nosemgrep: javascript.browser.security.improper-innerhtml
                icon.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="1" y1="1" x2="23" y2="23"/><path d="M16.72 11.06A10.94 10.94 0 0 1 19 12.55"/><path d="M5 12.55a10.94 10.94 0 0 1 5.17-2.39"/><path d="M10.71 5.05A16 16 0 0 1 22.58 9"/><path d="M1.42 9a15.91 15.91 0 0 1 4.7-2.88"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><circle cx="12" cy="20" r="1"/></svg>`;
                text.textContent = 'Sin conexión';
            }
        }

        // 2. Actualizar menú móvil (Nuevo)
        const mobileIcon = document.getElementById('mobile-status-icon');
        const mobileText = document.getElementById('mobile-status-text');
        const mobileSubtext = document.getElementById('mobile-status-subtext');

        if (mobileIcon && mobileText) {
            if (isOnline) {
                // nosemgrep: javascript.browser.security.improper-innerhtml
                mobileIcon.innerHTML = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color: var(--color-exito);"><path d="M5 12.55a11 11 0 0 1 14.08 0"></path><path d="M1.42 9a16 16 0 0 1 21.16 0"></path><path d="M8.53 16.11a6 6 0 0 1 6.95 0"></path><line x1="12" y1="20" x2="12.01" y2="20"></line></svg>`;
                mobileIcon.className = 'menu-icon svg-icon';

                mobileText.textContent = 'Conectado';
                mobileSubtext.textContent = 'Sincronización activa';
            } else {
                // nosemgrep: javascript.browser.security.improper-innerhtml
                mobileIcon.innerHTML = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color: var(--color-warning);"><line x1="1" y1="1" x2="23" y2="23"></line><path d="M16.72 11.06A10.94 10.94 0 0 1 19 12.55"></path><path d="M5 12.55a10.94 10.94 0 0 1 5.17-2.39"></path><path d="M10.71 5.05A16 16 0 0 1 22.58 9"></path><path d="M1.42 9a15.91 15.91 0 0 1 4.7-2.88"></path><path d="M8.53 16.11a6 6 0 0 1 6.95 0"></path><line x1="12" y1="20" x2="12.01" y2="20"></line></svg>`;
                mobileIcon.className = 'menu-icon svg-icon';

                mobileText.textContent = 'Sin Conexión';
                mobileSubtext.textContent = 'Modo Offline activo';
            }
        }
    }

    /**
     * Actualiza el contador de operaciones pendientes (Escritorio + Móvil)
     */
    async function updatePendingCount() {
        if (typeof OfflineStore === 'undefined') return;

        try {
            const count = await OfflineStore.getPendingCount();

            // Escritorio
            const badge = document.getElementById('offlinePendingCount');
            const btn = document.getElementById('offlinePendingBtn');

            if (badge) {
                badge.textContent = count;
                badge.style.display = count > 0 ? 'flex' : 'none';
            }
            if (btn) btn.classList.toggle('has-pending', count > 0);

            // Móvil
            const mobileBadge = document.getElementById('mobile-pending-badge');
            const mobileSubtext = document.getElementById('mobile-status-subtext');

            if (mobileBadge) {
                mobileBadge.textContent = count;
                mobileBadge.style.display = count > 0 ? 'inline-block' : 'none';
            }

            if (mobileSubtext && !navigator.onLine && count > 0) {
                mobileSubtext.textContent = `${count} pendientes de subir`;
            }

        } catch (e) {
            console.error('[OfflineUI] Error actualizando conteo:', e);
        }
    }

    /**
     * Actualiza la lista de operaciones pendientes en el panel
     */
    async function refreshPendingList() {
        if (typeof OfflineStore === 'undefined') return;

        const container = document.getElementById('pendingOperationsList');
        if (!container) return;

        try {
            const pending = await OfflineStore.getPendingOperations();

            if (pending.length === 0) {
                // nosemgrep: javascript.browser.security.improper-innerhtml
                container.innerHTML = `
                    <div class="offline-empty-state">
                        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                            <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
                            <polyline points="22 4 12 14.01 9 11.01"/>
                        </svg>
                        <p>No hay operaciones pendientes</p>
                    </div>
                `;
                return;
            }

            // nosemgrep: javascript.browser.security.insecure-document-method.insecure-document-method
            // Safe: Content comes from trusted local OfflineStore, not user input
            // nosemgrep: javascript.browser.security.improper-innerhtml
            container.innerHTML = pending.map(op => {
                const typeLabels = {
                    'CREATE_LOAN': 'Nuevo Préstamo',
                    'CREATE_PAYMENT': 'Abono',
                    'UPDATE_LOAN': 'Editar Préstamo'
                };

                const typeIcons = {
                    'CREATE_LOAN': '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2v20M2 12h20"/></svg>',
                    'CREATE_PAYMENT': '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 1v22M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>',
                    'UPDATE_LOAN': '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>'
                };

                const time = new Date(op.timestamp).toLocaleString('es-ES', {
                    hour: '2-digit',
                    minute: '2-digit',
                    day: '2-digit',
                    month: 'short'
                });

                return `
                    <div class="offline-operation-item" data-id="${op.id}">
                        <div class="offline-operation-icon">${typeIcons[op.type] || ''}</div>
                        <div class="offline-operation-info">
                            <span class="offline-operation-type">${escapeHtml(typeLabels[op.type] || op.type)}</span>
                            <span class="offline-operation-detail">${escapeHtml(op.data?.nombre_cliente || op.data?.nombre || 'Sin nombre')}</span>
                            <span class="offline-operation-time">${escapeHtml(time)}</span>
                        </div>
                        <div class="offline-operation-status status-${op.status}">
                            ${escapeHtml(op.status === 'pending' ? 'Pendiente' : op.status)}
                        </div>
                    </div>
                `;
            }).join('');

        } catch (e) {
            console.error('[OfflineUI] Error actualizando lista:', e);
        }
    }

    /**
     * Alterna la visibilidad del panel de pendientes
     */
    function togglePendingPanel() {
        if (!pendingPanel) return;

        const isHidden = pendingPanel.classList.toggle('hidden');
        if (!isHidden) {
            refreshPendingList();
        }
    }

    /**
     * Actualiza el tiempo de última sincronización
     */
    async function updateLastSyncTime() {
        if (typeof OfflineStore === 'undefined') return;

        try {
            const lastSync = await OfflineStore.getLastSyncTime('loans');
            const element = document.getElementById('lastSyncTime');

            if (element && lastSync) {
                const time = new Date(lastSync).toLocaleString('es-ES', {
                    hour: '2-digit',
                    minute: '2-digit',
                    day: '2-digit',
                    month: 'short'
                });
                element.textContent = `Última sync: ${time}`;
            }
        } catch (e) {
            console.error('[OfflineUI] Error obteniendo última sync:', e);
        }
    }

    /**
     * Dispara la sincronización manual
     */
    async function triggerSync() {
        if (!navigator.onLine) {
            if (window.Alerts) window.Alerts.warning('Sin conexión - No se puede sincronizar');
            return;
        }

        const btn = document.getElementById('manualSyncBtn');
        if (btn) {
            btn.disabled = true;
            btn.innerHTML = `
                <svg class="spinning" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M21 12a9 9 0 1 1-6.219-8.56"/>
                </svg>
                Sincronizando...
            `;
        }

        try {
            // Notificar al Service Worker
            if ('serviceWorker' in navigator && navigator.serviceWorker.controller) {
                navigator.serviceWorker.controller.postMessage({
                    type: 'SYNC_PENDING_REQUESTS'
                });
            }

            // También sincronizar operaciones del OfflineStore
            const syncedCount = await syncPendingOperations();

            if (syncedCount > 0 && window.Alerts) {
                window.Alerts.success(`Sincronización completada: ${syncedCount} operaciones subidas`);
            }

            await updatePendingCount();
            await refreshPendingList();
            await updateLastSyncTime();

        } catch (e) {
            console.error('[OfflineUI] Error en sincronización:', e);
            // Solo mostrar error si fue una acción manual (click en botón) o el error es crítico
            if (btn && window.Alerts) window.Alerts.error('Error durante la sincronización');
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = `
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <polyline points="23 4 23 10 17 10"/>
                        <polyline points="1 20 1 14 7 14"/>
                        <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>
                    </svg>
                    Sincronizar ahora
                `;
            }
        }
    }

    /**
     * Sincroniza operaciones pendientes con el servidor
     */
    async function syncPendingOperations() {
        if (typeof OfflineStore === 'undefined') {
            console.error('[OfflineUI] OfflineStore no está disponible');
            return;
        }

        const pending = await OfflineStore.getPendingOperations();
        if (window.__DEBUG__) console.log(`[OfflineUI] Operaciones pendientes a sincronizar: ${pending.length}`);

        if (pending.length === 0) {
            if (window.__DEBUG__) console.log('[OfflineUI] No hay operaciones pendientes');
            return 0;
        }

        let successCount = 0;
        // Obtener token CSRF una sola vez
        const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content');

        if (!csrfToken) {
            console.error('[OfflineUI] Token CSRF no encontrado - sincronización abortada');
            return 0;
        }

        if (window.__DEBUG__) console.log('[OfflineUI] Token CSRF obtenido correctamente');

        for (const op of pending) {
            try {
                // nosemgrep: javascript.browser.security.audit.console-log-format-string.console-log-format-string
                if (window.__DEBUG__) console.log(`[OfflineUI] Sincronizando operación: ${op.id} (${op.type})`);
                await OfflineStore.updateOperationStatus(op.id, 'syncing');

                let endpoint;
                let body;

                switch (op.type) {
                    case 'CREATE_LOAN':
                        endpoint = '/api/offline/sync/loan';
                        body = op.data;
                        break;
                    case 'CREATE_PAYMENT':
                        endpoint = '/api/offline/sync/payment';
                        body = op.data;
                        break;
                    default:
                        console.warn(`[OfflineUI] Tipo de operación no soportado: ${op.type}`);
                        continue;
                }

                // nosemgrep: javascript.browser.security.audit.console-log-format-string.console-log-format-string
                if (window.__DEBUG__) console.log(`[OfflineUI] Enviando a ${endpoint}:`, body);

                const response = await fetch(endpoint, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken
                    },
                    body: JSON.stringify(body),
                    credentials: 'same-origin'
                });

                // nosemgrep: javascript.browser.security.audit.console-log-format-string.console-log-format-string
                if (window.__DEBUG__) console.log(`[OfflineUI] Respuesta del servidor: ${response.status}`);

                if (response.ok) {
                    const result = await response.json();
                    // nosemgrep: javascript.browser.security.audit.console-log-format-string.console-log-format-string
                    if (window.__DEBUG__) console.log('[OfflineUI] Sincronización exitosa:', result);
                    await OfflineStore.markOperationSynced(op.id, result);
                    successCount++;
                    // No mostramos toast individual para no saturar si son muchos
                } else {
                    const errorText = await response.text();
                    // nosemgrep: javascript.browser.security.audit.console-log-format-string.console-log-format-string
                    console.error(`[OfflineUI] Error del servidor: ${response.status}`, errorText);
                    throw new Error(`HTTP ${response.status}: ${errorText}`);
                }

            } catch (e) {
                console.error(`[OfflineUI] Error sincronizando operación ${op.id}:`, e);
                await OfflineStore.markOperationFailed(op.id, e.message);
            }
        }

        return successCount;
    }



    /**
     * Actualiza toda la UI
     */
    async function updateUI() {
        updateConnectionStatus(navigator.onLine);
        await updatePendingCount();
        await updateLastSyncTime();
    }

    // =========================================================================
    // API PÚBLICA
    // =========================================================================

    return {
        init,
        updateUI,
        triggerSync,
        updatePendingCount,
        refreshPendingList
    };
})();

// Inicializar cuando el DOM esté listo
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => OfflineUI.init());
} else {
    OfflineUI.init();
}
