const SW_DEBUG = false;
const sw_log = (...args) => SW_DEBUG && console.log(...args);
const sw_error = (...args) => console.error(...args);
const sw_warn = (...args) => console.warn(...args);

const SW_VERSION = '3.2.11';
const CACHE_NAMES = {
    APP_SHELL: `prestamos-shell-v${SW_VERSION}`,
    ASSETS: `prestamos-assets-v${SW_VERSION}`,
    API: `prestamos-api-v${SW_VERSION}`,
    IMAGES: `prestamos-images-v${SW_VERSION}`
};

const OFFLINE_URL = '/offline';

// App Shell - Archivos críticos del nuevo sistema de diseño
const APP_SHELL_FILES = [
    '/static/css/app.css', // Nuevo sistema ITCSS
    '/static/manifest.json',
    '/static/favicon.ico',
    OFFLINE_URL
];

// Assets críticos del sistema de diseño
const DESIGN_SYSTEM_ASSETS = [
    '/static/css/app.css',
    '/static/css/core/_variables.css',
    '/static/css/core/_themes.css',
    '/static/css/components/offline-ui.css',
    '/static/js/core/validacion.js',
    '/static/js/core/offline-store.js'
];

// Iconos y recursos gráficos del PWA
const PWA_ASSETS = [
    '/static/icons/icon-192x192.png',
    '/static/icons/icon-512x512.png',
    '/static/favicon.ico'
];

// ============================================================================
// INSTALACIÓN DEL SERVICE WORKER
// ============================================================================

self.addEventListener('install', event => {
    sw_log(`[SW] Instalando Service Worker v${SW_VERSION}`);

    event.waitUntil(
        Promise.all([
            // Cache App Shell
            caches.open(CACHE_NAMES.APP_SHELL).then(cache => {
                sw_log('[SW] Cacheando App Shell');
                return cache.addAll(APP_SHELL_FILES);
            }),

            // Cache Assets del sistema de diseño
            caches.open(CACHE_NAMES.ASSETS).then(cache => {
                sw_log('[SW] Cacheando assets del sistema de diseño');
                return cache.addAll([...DESIGN_SYSTEM_ASSETS, ...PWA_ASSETS]);
            }),

            // No precachear HTML autenticado. La respuesta puede contener datos
            // financieros de otro usuario y además quedar obsoleta tras logout.
            Promise.resolve()
        ])
            .then(() => {
                sw_log('[SW] Instalación completada exitosamente');
                return self.skipWaiting(); // Activar inmediatamente
            })
            .catch(error => {
                console.error('[SW] Error durante la instalación:', error);
            })
    );
});

// ============================================================================
// ACTIVACIÓN DEL SERVICE WORKER
// ============================================================================

self.addEventListener('activate', event => {
    sw_log(`[SW] Activando Service Worker v${SW_VERSION}`);

    const currentCacheNames = Object.values(CACHE_NAMES);

    event.waitUntil(
        caches.keys()
            .then(cacheNames => {
                // Limpiar caches antiguos que no están en la lista actual
                return Promise.all(
                    cacheNames.map(cacheName => {
                        if (!currentCacheNames.includes(cacheName)) {
                            sw_log('[SW] Eliminando cache obsoleto:', cacheName);
                            return caches.delete(cacheName);
                        }
                    })
                );
            })
            .then(() => {
                sw_log('[SW] Service Worker activado y controlando todas las páginas');
                return self.clients.claim(); // Controlar todas las páginas inmediatamente
            })
            .then(() => {
                // Notificar a todas las páginas que el SW está listo
                return self.clients.matchAll().then(clients => {
                    clients.forEach(client => {
                        client.postMessage({
                            type: 'SW_ACTIVATED',
                            version: SW_VERSION
                        });
                    });
                });
            })
    );
});

// Interceptar peticiones de red
self.addEventListener('fetch', event => {
    const request = event.request;
    const url = new URL(request.url);

    // Solo manejar peticiones HTTP/HTTPS
    if (!request.url.startsWith('http')) {
        return;
    }

    // =========================================================================
    // IMPORTANTE: Dejar pasar recursos externos sin interceptar
    // Estos recursos tienen sus propios CDNs y no deben ser cacheados por el SW
    // =========================================================================
    const EXTERNAL_DOMAINS = [
        'fonts.googleapis.com',
        'fonts.gstatic.com',
        'unpkg.com',
        'cdn.jsdelivr.net',
        'cdnjs.cloudflare.com'
    ];

    const isExternalResource = EXTERNAL_DOMAINS.some(domain => url.hostname.includes(domain));
    
    if (isExternalResource) {
        // No interceptar - dejar que el navegador maneje normalmente
        return;
    }

    // Estrategia especial para CSS: Network First con cache de fallback
    if (request.destination === 'style' || url.pathname.endsWith('.css')) {
        event.respondWith(
            fetch(request)
                .then(response => {
                    sw_log('[SW] CSS actualizado desde red:', request.url);
                    // Cachear la nueva versión
                    if (response.status === 200 && response.type === 'basic') {
                        const responseClone = response.clone();
                        caches.open(CACHE_NAMES.ASSETS)
                            .then(cache => {
                                cache.put(request, responseClone);
                            });
                    }
                    return response;
                })
                .catch(() => {
                    sw_log('[SW] Red falló, intentando desde cache para CSS:', request.url);
                    return caches.match(request);
                })
        );
        return;
    }

    // Estrategia Cache First para otros recursos estáticos
    if (request.destination === 'script' ||
        request.destination === 'image' ||
        url.pathname.startsWith('/static/')) {

        event.respondWith(
            caches.match(request)
                .then(response => {
                    if (response) {
                        sw_log('[SW] Sirviendo desde cache:', request.url);
                        return response;
                    }

                    // Si no está en cache, traer de la red y cachear
                    return fetch(request)
                        .then(response => {
                            // Solo cachear respuestas exitosas y seguras
                            if (response.status === 200 && response.type === 'basic' &&
                                _esSegurosCache(response)) {
                                const responseClone = response.clone();
                                caches.open(CACHE_NAMES.ASSETS)
                                    .then(cache => {
                                        cache.put(request, responseClone);
                                    });
                            }
                            return response;
                        });
                })
                .catch(() => {
                    sw_log('[SW] Error al cargar recurso estático:', request.url);
                })
        );
        return;
    }

    // Estrategia Network First para páginas dinámicas
    if (request.method === 'GET' && (request.headers.get('accept') || '').includes('text/html')) {
        event.respondWith(
            fetch(request)
                .then(response => response)
                .catch(() => {
                    sw_log('[SW] Sin conexión, mostrando página offline');
                    return caches.match(OFFLINE_URL);
                })
        );
        return;
    }

    // Las escrituras financieras deben llegar directamente al servidor. No
    // persistir formularios genéricos: podrían contener contraseñas, CSRF o
    // registrar dos veces un préstamo/abono al reintentar.
    if (request.method !== 'GET') {
        return;
    }

    // Para el resto de peticiones, intentar red primero
    event.respondWith(
        fetch(request)
            .catch(() => {
                sw_log('[SW] Petición falló y no hay fallback:', request.url);
                return new Response('Sin conexión', { status: 503 });
            })
    );
});

// Función de validación de seguridad para cache
function _esSegurosCache(response) {
    try {
        // Verificar headers de seguridad
        const contentType = response.headers.get('content-type') || '';
        const cacheControl = response.headers.get('cache-control') || '';

        // No cachear respuestas con directivas no-cache o no-store
        if (cacheControl.includes('no-cache') || cacheControl.includes('no-store')) {
            return false;
        }

        // No cachear respuestas con tipos de contenido potencialmente peligrosos
        const tiposPeligrosos = [
            'application/octet-stream',
            'application/x-msdownload',
            'application/x-executable'
        ];

        if (tiposPeligrosos.some(tipo => contentType.includes(tipo))) {
            return false;
        }

        // Verificar que no tenga headers sospechosos
        const xFrameOptions = response.headers.get('x-frame-options');
        if (xFrameOptions && xFrameOptions.toLowerCase() === 'allowall') {
            return false;
        }

        return true;

    } catch (error) {
        console.warn('[SW] Error validando respuesta para cache:', error);
        return false;
    }
}

// Log de estado
sw_log('[SW] Service Worker del Sistema de Préstamos cargado exitosamente');

// Actualizar datos offline (préstamos y clientes)
async function refreshOfflineData() {
    sw_log('[SW] Actualizando datos offline...');
    const refreshed = { loans: false, clients: false };
    let sessionInvalid = false;

    try {
        const db = await openDB();

        // Actualizar préstamos
        try {
            const loansData = await fetchAllOfflinePages('/api/offline/loans', 'loans');

            if (loansData) {
                await replaceStoreAtomically(
                    db,
                    'loans',
                    loansData.items,
                    'loans_last_sync',
                    loansData.version
                );
                refreshed.loans = true;

                sw_log(`[SW] ${loansData.items.length} préstamos actualizados`);
            }
        } catch (e) {
            sessionInvalid = sessionInvalid || isSessionInvalidError(e);
            console.error('[SW] Error actualizando préstamos:', e);
        }

        // Actualizar clientes
        try {
            if (sessionInvalid) throw new Error('Sesión inválida');
            const clientsData = await fetchAllOfflinePages('/api/offline/clients', 'clients');

            if (clientsData) {
                await replaceStoreAtomically(
                    db,
                    'clients',
                    clientsData.items,
                    'clients_last_sync',
                    clientsData.version
                );
                refreshed.clients = true;

                sw_log(`[SW] ${clientsData.items.length} clientes actualizados`);
            }
        } catch (e) {
            sessionInvalid = sessionInvalid || isSessionInvalidError(e);
            console.error('[SW] Error actualizando clientes:', e);
        }

        if (sessionInvalid) {
            const clientsClosed = await requestClientsToCloseOfflineStorage();
            let storageCleared = clientsClosed && await clearOfflineDataAtomically(db);
            if (!storageCleared) {
                storageCleared = await deleteOfflineDatabase(db);
            }
            notifyClients('SESSION_INVALID', {
                timestamp: new Date().toISOString(),
                storageCleared
            });
        } else {
            const refreshedCount = Object.values(refreshed).filter(Boolean).length;
            const eventType = refreshedCount === 2
                ? 'DATA_REFRESHED'
                : refreshedCount === 1
                    ? 'DATA_REFRESH_PARTIAL'
                    : 'DATA_REFRESH_FAILED';
            notifyClients(eventType, {
                timestamp: new Date().toISOString(),
                refreshed
            });
        }

    } catch (error) {
        console.error('[SW] Error actualizando datos offline:', error);
    }
}

async function fetchAllOfflinePages(endpoint, collectionKey) {
    const pageSize = 500;
    const items = [];
    let offset = 0;
    let version = new Date().toISOString();

    while (true) {
        const url = new URL(endpoint, self.location.origin);
        url.searchParams.set('limit', pageSize);
        url.searchParams.set('offset', offset);
        const response = await fetch(url, { credentials: 'same-origin' });
        const responseUrl = new URL(response.url || url.toString(), self.location.origin);
        const responseType = response.headers.get('content-type') || '';

        if (response.redirected && responseUrl.pathname.includes('/login')) {
            const error = new Error('Sesión inválida');
            error.name = 'OfflineSessionInvalid';
            throw error;
        }

        if (!response.ok) {
            const error = new Error(`No se pudo sincronizar ${collectionKey}: ${response.status}`);
            if (response.status === 401 || response.status === 403) {
                error.name = 'OfflineSessionInvalid';
            }
            throw error;
        }

        if (!responseType.includes('application/json')) {
            throw new Error(`Respuesta inválida al sincronizar ${collectionKey}`);
        }

        const data = await response.json();
        const pageItems = Array.isArray(data[collectionKey]) ? data[collectionKey] : [];
        if (!data.success || (!Array.isArray(data[collectionKey]) && data.success)) {
            throw new Error(`Respuesta inválida al sincronizar ${collectionKey}`);
        }

        items.push(...pageItems);
        version = data.version || version;
        offset += pageItems.length;

        if (!data.has_more || pageItems.length === 0) break;
    }

    return { items, version };
}

function isSessionInvalidError(error) {
    return error?.name === 'OfflineSessionInvalid';
}

// ============================================================================
// HELPER FUNCTIONS PARA INDEXEDDB EN SW
// ============================================================================

function openDB() {
    return new Promise((resolve, reject) => {
        const request = indexedDB.open('prestamos-offline-db', 3);

        request.onupgradeneeded = (event) => {
            const db = event.target.result;

            // Crear stores si no existen
            if (!db.objectStoreNames.contains('loans')) {
                const store = db.createObjectStore('loans', { keyPath: 'id' });
                store.createIndex('nombre_cliente', 'nombre_cliente', { unique: false });
            }

            if (!db.objectStoreNames.contains('clients')) {
                db.createObjectStore('clients', { keyPath: 'nombre' });
            }

            // Eliminar colas de escritura de versiones anteriores. Nunca se
            // deben reintentar formularios financieros automáticamente.
            for (const storeName of ['pendingOperations', 'pendingRequests']) {
                if (db.objectStoreNames.contains(storeName)) {
                    db.deleteObjectStore(storeName);
                }
            }

            if (!db.objectStoreNames.contains('syncMeta')) {
                db.createObjectStore('syncMeta', { keyPath: 'key' });
            }
        };

        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
    });
}

function replaceStoreAtomically(db, storeName, items, syncKey, version) {
    return new Promise((resolve, reject) => {
        let transaction;
        try {
            transaction = db.transaction([storeName, 'syncMeta'], 'readwrite');
            const store = transaction.objectStore(storeName);
            const metadata = transaction.objectStore('syncMeta');

            transaction.oncomplete = () => resolve(true);
            transaction.onerror = () => reject(transaction.error || new Error('Error de transacción'));
            transaction.onabort = () => reject(transaction.error || new Error('Transacción abortada'));

            store.clear();
            for (const item of items) store.put(item);
            metadata.put({ key: syncKey, value: version });
        } catch (error) {
            reject(error);
        }
    });
}

function clearOfflineDataAtomically(db) {
    return new Promise((resolve) => {
        let transaction;
        try {
            transaction = db.transaction(['loans', 'clients', 'syncMeta'], 'readwrite');
            transaction.oncomplete = () => resolve(true);
            transaction.onerror = () => resolve(false);
            transaction.onabort = () => resolve(false);
            transaction.objectStore('loans').clear();
            transaction.objectStore('clients').clear();
            transaction.objectStore('syncMeta').clear();
        } catch (error) {
            resolve(false);
        }
    });
}

function deleteOfflineDatabase(db) {
    return new Promise((resolve) => {
        try {
            db.close();
            const request = indexedDB.deleteDatabase('prestamos-offline-db');
            request.onsuccess = () => resolve(true);
            request.onerror = () => resolve(false);
            request.onblocked = () => resolve(false);
        } catch (error) {
            resolve(false);
        }
    });
}

function requestClientsToCloseOfflineStorage() {
    return self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
        if (clients.length === 0) return true;

        return Promise.all(clients.map((client) => new Promise((resolve) => {
            const channel = new MessageChannel();
            const timeout = setTimeout(() => resolve(false), 1000);
            channel.port1.onmessage = () => {
                clearTimeout(timeout);
                resolve(true);
            };
            client.postMessage({ type: 'SESSION_INVALID_PENDING' }, [channel.port2]);
        }))).then((results) => results.every(Boolean));
    });
}

function clearStore(db, storeName) {
    return new Promise((resolve, reject) => {
        try {
            const transaction = db.transaction([storeName], 'readwrite');
            const store = transaction.objectStore(storeName);
            const request = store.clear();

            request.onsuccess = () => resolve(true);
            request.onerror = () => reject(request.error);
        } catch (e) {
            resolve(false);
        }
    });
}

// ============================================================================
// NOTIFICACIONES A CLIENTES
// ============================================================================

function notifyClients(type, data) {
    self.clients.matchAll().then(clients => {
        clients.forEach(client => {
            client.postMessage({
                type: type,
                ...data
            });
        });
    });
}

// ============================================================================
// EVENTOS DE CONECTIVIDAD
// ============================================================================

// Escuchar cuando el navegador vuelve a estar online (delegado desde clientes)
self.addEventListener('message', event => {
    if (event.data && event.data.type === 'SYNC_PENDING_REQUESTS') {
        sw_log('[SW] Sincronización de escrituras offline desactivada');
        notifyClients('SYNC_DISABLED', {
            reason: 'Las operaciones financieras requieren conexión'
        });
    }

    if (event.data && event.data.type === 'CHECK_UPDATE') {
        sw_log('[SW] Verificando actualizaciones...');
        self.registration.update();
    }

    if (event.data && event.data.type === 'REFRESH_OFFLINE_DATA') {
        sw_log('[SW] Solicitada actualización de datos offline');
        event.waitUntil(refreshOfflineData());
    }

    if (event.data && event.data.type === 'ONLINE_RESTORED') {
        sw_log('[SW] Conexión restaurada - actualizando datos de solo lectura');
        event.waitUntil(refreshOfflineData());
    }
});
