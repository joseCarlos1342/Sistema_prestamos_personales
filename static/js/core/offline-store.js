/**
 * Offline Store Manager - Sistema de Préstamos PWA
 * =================================================
 * Gestión centralizada de IndexedDB para almacenamiento offline.
 * 
 * Stores:
 * - loans: Préstamos cacheados para consulta offline
 * - clients: Clientes con préstamos activos
 * - syncMeta: Metadatos de sincronización (versiones, timestamps)
 */

const OfflineStore = (function () {
    'use strict';

    const DB_NAME = 'prestamos-offline-db';
    const DB_VERSION = 3;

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
        syncMeta: {
            keyPath: 'key'
        }
    };

    let dbInstance = null;
    let dbOpenGeneration = 0;
    let dbOpening = null;

    /**
     * Inicializa o abre la base de datos IndexedDB
     */
    async function initDB() {
        if (!canInitializeOfflineStore()) {
            throw new Error('Almacenamiento offline no disponible');
        }
        if (dbInstance) return dbInstance;
        if (dbOpening) return dbOpening;

        const openGeneration = ++dbOpenGeneration;
        const opening = new Promise((resolve, reject) => {
            const request = indexedDB.open(DB_NAME, DB_VERSION);

            request.onerror = () => {
                if (window.__DEBUG__) console.error('[OfflineStore] Error abriendo DB:', request.error);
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

                // Eliminar colas de escritura de versiones anteriores. Las
                // operaciones financieras offline ya no se reintentan.
                ['pendingOperations', 'pendingRequests'].forEach(storeName => {
                    if (db.objectStoreNames.contains(storeName)) {
                        db.deleteObjectStore(storeName);
                    }
                });
            };

            request.onsuccess = () => {
                if (openGeneration !== dbOpenGeneration) {
                    request.result.close();
                    reject(new Error('Apertura de almacenamiento cancelada'));
                    return;
                }
                dbInstance = request.result;
                if (window.__DEBUG__) console.log('[OfflineStore] DB inicializada correctamente');
                resolve(dbInstance);
            };
        });
        dbOpening = opening;
        return opening.finally(() => {
            if (dbOpening === opening) dbOpening = null;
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
        const loansSync = await getLastSyncTime('loans');
        const clientsSync = await getLastSyncTime('clients');

        return {
            loansCount: loans.length,
            clientsCount: clients.length,
            loansLastSync: loansSync,
            clientsLastSync: clientsSync,
            isOnline: navigator.onLine
        };
    }

    function close() {
        dbOpenGeneration += 1;
        dbOpening = null;
        if (!dbInstance) return;
        dbInstance.close();
        dbInstance = null;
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

        // Sincronización
        getLastSyncTime,
        hasOfflineData,
        getStats,
        close,

    };
})();

function canInitializeOfflineStore() {
    try {
        if (localStorage.getItem('prestamos-offline-invalidated') === 'true') return false;
        const probeKey = '__prestamos_offline_probe__';
        localStorage.setItem(probeKey, 'ok');
        const writable = localStorage.getItem(probeKey) === 'ok';
        localStorage.removeItem(probeKey);
        return writable;
    } catch (error) {
        return false;
    }
}

// Inicializar automáticamente solo cuando el almacenamiento es seguro.
if (canInitializeOfflineStore()) {
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => OfflineStore.initDB());
    } else {
        OfflineStore.initDB();
    }
}

// Exportar para uso en módulos
if (typeof module !== 'undefined' && module.exports) {
    module.exports = OfflineStore;
}
