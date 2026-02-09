/**
 * Offline Store Manager - Sistema de Préstamos PWA
 * =================================================
 * Gestión centralizada de IndexedDB para almacenamiento offline.
 * 
 * Stores:
 * - loans: Préstamos cacheados para consulta offline
 * - clients: Clientes con préstamos activos
 * - pendingOperations: Cola de operaciones pendientes de sincronización
 * - syncMeta: Metadatos de sincronización (versiones, timestamps)
 */

const OfflineStore = (function () {
    'use strict';

    const DB_NAME = 'prestamos-offline-db';
    const DB_VERSION = 2;

    // Configuración de stores
    const STORES_CONFIG = {
        loans: {
            keyPath: 'id',
            indexes: [
                { name: 'nombre_cliente', keyPath: 'nombre_cliente', unique: false },
                { name: 'estado', keyPath: 'estado', unique: false },
                { name: 'last_sync', keyPath: 'last_sync', unique: false }
            ]
        },
        clients: {
            keyPath: 'nombre',
            indexes: [
                { name: 'categoria_riesgo', keyPath: 'categoria_riesgo', unique: false },
                { name: 'last_sync', keyPath: 'last_sync', unique: false }
            ]
        },
        pendingOperations: {
            keyPath: 'id',
            indexes: [
                { name: 'type', keyPath: 'type', unique: false },
                { name: 'timestamp', keyPath: 'timestamp', unique: false },
                { name: 'status', keyPath: 'status', unique: false }
            ]
        },
        pendingRequests: {
            keyPath: 'id',
            indexes: [
                { name: 'timestamp', keyPath: 'timestamp', unique: false }
            ]
        },
        syncMeta: {
            keyPath: 'key'
        }
    };

    // Tipos de operaciones
    const OPERATION_TYPES = {
        CREATE_LOAN: 'CREATE_LOAN',
        CREATE_PAYMENT: 'CREATE_PAYMENT',
        UPDATE_LOAN: 'UPDATE_LOAN'
    };

    // Estados de operaciones
    const OPERATION_STATUS = {
        PENDING: 'pending',
        SYNCING: 'syncing',
        SYNCED: 'synced',
        FAILED: 'failed'
    };

    let dbInstance = null;

    /**
     * Inicializa o abre la base de datos IndexedDB
     */
    async function initDB() {
        if (dbInstance) return dbInstance;

        return new Promise((resolve, reject) => {
            const request = indexedDB.open(DB_NAME, DB_VERSION);

            request.onerror = () => {
                console.error('[OfflineStore] Error abriendo DB:', request.error);
                reject(request.error);
            };

            request.onupgradeneeded = (event) => {
                const db = event.target.result;
                if (window.__DEBUG__) console.log('[OfflineStore] Actualizando esquema de DB a versión', DB_VERSION);

                // Crear stores si no existen
                Object.entries(STORES_CONFIG).forEach(([storeName, config]) => {
                    let store;

                    if (!db.objectStoreNames.contains(storeName)) {
                        store = db.createObjectStore(storeName, { keyPath: config.keyPath });
                        if (window.__DEBUG__) console.log(`[OfflineStore] Store creado: ${storeName}`);
                    } else {
                        store = event.target.transaction.objectStore(storeName);
                    }

                    // Crear índices
                    if (config.indexes) {
                        config.indexes.forEach(idx => {
                            if (!store.indexNames.contains(idx.name)) {
                                store.createIndex(idx.name, idx.keyPath, { unique: idx.unique });
                            }
                        });
                    }
                });
            };

            request.onsuccess = () => {
                dbInstance = request.result;
                if (window.__DEBUG__) console.log('[OfflineStore] DB inicializada correctamente');
                resolve(dbInstance);
            };
        });
    }

    /**
     * Obtiene una transacción para un store
     */
    async function getTransaction(storeName, mode = 'readonly') {
        const db = await initDB();
        return db.transaction([storeName], mode);
    }

    /**
     * Guarda un elemento en un store
     */
    async function put(storeName, data) {
        const db = await initDB();
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([storeName], 'readwrite');
            const store = transaction.objectStore(storeName);

            // Agregar timestamp de sincronización
            const dataWithMeta = {
                ...data,
                last_sync: new Date().toISOString()
            };

            const request = store.put(dataWithMeta);
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
        });
    }

    /**
     * Guarda múltiples elementos en un store
     */
    async function putMany(storeName, items) {
        const db = await initDB();
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([storeName], 'readwrite');
            const store = transaction.objectStore(storeName);
            const timestamp = new Date().toISOString();

            let completed = 0;
            const total = items.length;

            items.forEach(item => {
                const dataWithMeta = { ...item, last_sync: timestamp };
                const request = store.put(dataWithMeta);

                request.onsuccess = () => {
                    completed++;
                    if (completed === total) resolve(completed);
                };

                request.onerror = () => reject(request.error);
            });

            if (total === 0) resolve(0);
        });
    }

    /**
     * Obtiene un elemento por su clave primaria
     */
    async function get(storeName, key) {
        const db = await initDB();
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([storeName], 'readonly');
            const store = transaction.objectStore(storeName);
            const request = store.get(key);

            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
        });
    }

    /**
     * Obtiene todos los elementos de un store
     */
    async function getAll(storeName, indexName = null, range = null) {
        const db = await initDB();
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([storeName], 'readonly');
            const store = transaction.objectStore(storeName);

            let target = store;
            if (indexName) {
                target = store.index(indexName);
            }

            const request = range ? target.getAll(range) : target.getAll();

            request.onsuccess = () => resolve(request.result || []);
            request.onerror = () => reject(request.error);
        });
    }

    /**
     * Elimina un elemento de un store
     */
    async function remove(storeName, key) {
        const db = await initDB();
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([storeName], 'readwrite');
            const store = transaction.objectStore(storeName);
            const request = store.delete(key);

            request.onsuccess = () => resolve(true);
            request.onerror = () => reject(request.error);
        });
    }

    /**
     * Limpia un store completamente
     */
    async function clear(storeName) {
        const db = await initDB();
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([storeName], 'readwrite');
            const store = transaction.objectStore(storeName);
            const request = store.clear();

            request.onsuccess = () => resolve(true);
            request.onerror = () => reject(request.error);
        });
    }

    // =========================================================================
    // OPERACIONES DE PRÉSTAMOS
    // =========================================================================

    /**
     * Guarda préstamos para consulta offline
     */
    async function saveLoans(loans) {
        if (window.__DEBUG__) console.log(`[OfflineStore] Guardando ${loans.length} préstamos offline`);
        await putMany('loans', loans);
        await put('syncMeta', { key: 'loans_last_sync', value: new Date().toISOString() });
    }

    /**
     * Obtiene préstamos cacheados
     */
    async function getLoans() {
        return await getAll('loans');
    }

    /**
     * Obtiene un préstamo por ID
     */
    async function getLoan(loanId) {
        return await get('loans', loanId);
    }

    // =========================================================================
    // OPERACIONES DE CLIENTES
    // =========================================================================

    /**
     * Guarda clientes para consulta offline  
     */
    async function saveClients(clients) {
        if (window.__DEBUG__) console.log(`[OfflineStore] Guardando ${clients.length} clientes offline`);
        await putMany('clients', clients);
        await put('syncMeta', { key: 'clients_last_sync', value: new Date().toISOString() });
    }

    /**
     * Obtiene clientes cacheados
     */
    async function getClients() {
        return await getAll('clients');
    }

    // =========================================================================
    // COLA DE OPERACIONES PENDIENTES
    // =========================================================================

    /**
     * Genera un ID único para operaciones pendientes
     */
    function generateOperationId() {
        return `op_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    }

    /**
     * Encola una operación para sincronización posterior
     */
    async function queueOperation(type, data, metadata = {}) {
        const operation = {
            id: generateOperationId(),
            type: type,
            data: data,
            metadata: metadata,
            timestamp: Date.now(),
            status: OPERATION_STATUS.PENDING,
            retries: 0,
            createdAt: new Date().toISOString()
        };

        await put('pendingOperations', operation);
        // nosemgrep: javascript.browser.security.audit.console-log-format-string.console-log-format-string
        if (window.__DEBUG__) console.log(`[OfflineStore] Operación encolada: ${type}`, operation.id);

        // Disparar evento para actualizar UI
        window.dispatchEvent(new CustomEvent('offlineOperationQueued', {
            detail: operation
        }));

        return operation;
    }

    /**
     * Obtiene todas las operaciones pendientes
     */
    async function getPendingOperations() {
        const all = await getAll('pendingOperations');
        return all.filter(op => op.status === OPERATION_STATUS.PENDING);
    }

    /**
     * Obtiene el conteo de operaciones pendientes
     */
    async function getPendingCount() {
        const pending = await getPendingOperations();
        return pending.length;
    }

    /**
     * Actualiza el estado de una operación
     */
    async function updateOperationStatus(operationId, status, error = null) {
        const operation = await get('pendingOperations', operationId);
        if (operation) {
            operation.status = status;
            operation.lastUpdated = new Date().toISOString();
            if (error) operation.error = error;
            if (status === OPERATION_STATUS.SYNCING) operation.retries++;

            await put('pendingOperations', operation);
        }
        return operation;
    }

    /**
     * Marca una operación como sincronizada y la elimina
     */
    async function markOperationSynced(operationId, serverResponse = null) {
        const operation = await get('pendingOperations', operationId);
        if (operation) {
            // Si la operación creó un préstamo, actualizar el ID temporal con el real
            if (operation.type === OPERATION_TYPES.CREATE_LOAN && serverResponse?.loan_id) {
                // El préstamo ahora tiene un ID real del servidor
                if (window.__DEBUG__) console.log(`[OfflineStore] Préstamo sincronizado con ID real: ${serverResponse.loan_id}`);
            }

            await remove('pendingOperations', operationId);

            window.dispatchEvent(new CustomEvent('offlineOperationSynced', {
                detail: { operation, serverResponse }
            }));
        }
    }

    /**
     * Marca una operación como fallida
     */
    async function markOperationFailed(operationId, error) {
        await updateOperationStatus(operationId, OPERATION_STATUS.FAILED, error);

        window.dispatchEvent(new CustomEvent('offlineOperationFailed', {
            detail: { operationId, error }
        }));
    }

    // =========================================================================
    // SINCRONIZACIÓN
    // =========================================================================

    /**
     * Obtiene el timestamp de última sincronización
     */
    async function getLastSyncTime(dataType = 'loans') {
        const meta = await get('syncMeta', `${dataType}_last_sync`);
        return meta?.value || null;
    }

    /**
     * Verifica si hay datos offline disponibles
     */
    async function hasOfflineData() {
        const loans = await getLoans();
        return loans.length > 0;
    }

    /**
     * Obtiene estadísticas del almacenamiento offline
     */
    async function getStats() {
        const loans = await getLoans();
        const clients = await getClients();
        const pending = await getPendingOperations();
        const loansSync = await getLastSyncTime('loans');
        const clientsSync = await getLastSyncTime('clients');

        return {
            loansCount: loans.length,
            clientsCount: clients.length,
            pendingCount: pending.length,
            loansLastSync: loansSync,
            clientsLastSync: clientsSync,
            isOnline: navigator.onLine
        };
    }

    // =========================================================================
    // API PÚBLICA
    // =========================================================================

    return {
        // Inicialización
        initDB,

        // Operaciones genéricas
        put,
        putMany,
        get,
        getAll,
        remove,
        clear,

        // Préstamos
        saveLoans,
        getLoans,
        getLoan,

        // Clientes
        saveClients,
        getClients,

        // Cola de operaciones
        queueOperation,
        getPendingOperations,
        getPendingCount,
        updateOperationStatus,
        markOperationSynced,
        markOperationFailed,

        // Sincronización
        getLastSyncTime,
        hasOfflineData,
        getStats,

        // Constantes
        OPERATION_TYPES,
        OPERATION_STATUS
    };
})();

// Inicializar automáticamente cuando el DOM esté listo
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => OfflineStore.initDB());
} else {
    OfflineStore.initDB();
}

// Exportar para uso en módulos
if (typeof module !== 'undefined' && module.exports) {
    module.exports = OfflineStore;
}
