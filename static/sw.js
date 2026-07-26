const SW_DEBUG = false;
const sw_log = (...args) => SW_DEBUG && console.log(...args);
const sw_error = (...args) => console.error(...args);
const sw_warn = (...args) => console.warn(...args);

const SW_VERSION = '3.2.6';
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

    try {
        const db = await openDB();

        // Actualizar préstamos
        try {
            const loansResponse = await fetch('/api/offline/loans', {
                credentials: 'same-origin'
            });

            if (loansResponse.ok) {
                const loansData = await loansResponse.json();

                if (loansData.success && loansData.loans) {
                    // Limpiar préstamos antiguos y guardar nuevos
                    await clearStore(db, 'loans');

                    for (const loan of loansData.loans) {
                        await putToStore(db, 'loans', loan);
                    }

                    // Guardar metadata de sincronización
                    await putToStore(db, 'syncMeta', {
                        key: 'loans_last_sync',
                        value: loansData.version
                    });

                    sw_log(`[SW] ${loansData.loans.length} préstamos actualizados`);
                }
            }
        } catch (e) {
            console.error('[SW] Error actualizando préstamos:', e);
        }

        // Actualizar clientes
        try {
            const clientsResponse = await fetch('/api/offline/clients', {
                credentials: 'same-origin'
            });

            if (clientsResponse.ok) {
                const clientsData = await clientsResponse.json();

                if (clientsData.success && clientsData.clients) {
                    await clearStore(db, 'clients');

                    for (const client of clientsData.clients) {
                        await putToStore(db, 'clients', client);
                    }

                    await putToStore(db, 'syncMeta', {
                        key: 'clients_last_sync',
                        value: clientsData.version
                    });

                    sw_log(`[SW] ${clientsData.clients.length} clientes actualizados`);
                }
            }
        } catch (e) {
            console.error('[SW] Error actualizando clientes:', e);
        }

        notifyClients('DATA_REFRESHED', {
            timestamp: new Date().toISOString()
        });

    } catch (error) {
        console.error('[SW] Error actualizando datos offline:', error);
    }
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

function putToStore(db, storeName, data) {
    return new Promise((resolve, reject) => {
        try {
            const transaction = db.transaction([storeName], 'readwrite');
            const store = transaction.objectStore(storeName);
            const request = store.put(data);

            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
        } catch (e) {
            resolve(null);
        }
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
        refreshOfflineData();
    }

    if (event.data && event.data.type === 'ONLINE_RESTORED') {
        sw_log('[SW] Conexión restaurada - actualizando datos de solo lectura');
        refreshOfflineData();
    }
});
