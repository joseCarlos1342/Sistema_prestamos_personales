// Service Worker para PWA del Sistema de Préstamos
// Versión 1.0 - Funcionalidades básicas offline

const CACHE_NAME = 'prestamos-pwa-v1.0';
const OFFLINE_URL = '/offline.html';

// Archivos críticos para funcionar offline
const CORE_FILES = [
    '/',
    '/static/style.css',
    '/static/js/validacion.js',
    '/static/manifest.json',
    '/static/favicon.ico'
];

// Páginas importantes para cachear
const PAGES_TO_CACHE = [
    '/',
    '/dashboard_unificado',
    '/alertas',
    '/clientes',
    '/calendario',
    '/admin',
    OFFLINE_URL
];

// Recursos estáticos
const STATIC_RESOURCES = [
    '/static/style.css',
    '/static/js/validacion.js',
    '/static/favicon.ico'
];

// Instalación del Service Worker
self.addEventListener('install', event => {
    console.log('[SW] Instalando Service Worker v1.0');
    
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then(cache => {
                console.log('[SW] Cacheando archivos principales');
                return cache.addAll([...CORE_FILES, ...STATIC_RESOURCES]);
            })
            .then(() => {
                console.log('[SW] Archivos principales cacheados exitosamente');
                return self.skipWaiting(); // Activar inmediatamente
            })
            .catch(error => {
                console.error('[SW] Error durante la instalación:', error);
            })
    );
});

// Activación del Service Worker
self.addEventListener('activate', event => {
    console.log('[SW] Activando Service Worker v1.0');
    
    event.waitUntil(
        caches.keys()
            .then(cacheNames => {
                return Promise.all(
                    cacheNames.map(cacheName => {
                        // Limpiar caches antiguos
                        if (cacheName !== CACHE_NAME) {
                            console.log('[SW] Eliminando cache antiguo:', cacheName);
                            return caches.delete(cacheName);
                        }
                    })
                );
            })
            .then(() => {
                console.log('[SW] Service Worker activado y listo');
                return self.clients.claim(); // Controlar todas las páginas inmediatamente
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
    
    // Estrategia Cache First para recursos estáticos
    if (request.destination === 'style' || 
        request.destination === 'script' || 
        request.destination === 'image' ||
        url.pathname.startsWith('/static/')) {
        
        event.respondWith(
            caches.match(request)
                .then(response => {
                    if (response) {
                        console.log('[SW] Sirviendo desde cache:', request.url);
                        return response;
                    }
                    
                    // Si no está en cache, traer de la red y cachear
                    return fetch(request)
                        .then(response => {
                            // Solo cachear respuestas exitosas
                            if (response.status === 200 && response.type === 'basic') {
                                const responseClone = response.clone();
                                caches.open(CACHE_NAME)
                                    .then(cache => {
                                        cache.put(request, responseClone);
                                    });
                            }
                            return response;
                        });
                })
                .catch(() => {
                    console.log('[SW] Error al cargar recurso estático:', request.url);
                })
        );
        return;
    }
    
    // Estrategia Network First para páginas dinámicas
    if (request.method === 'GET' && request.headers.get('accept').includes('text/html')) {
        event.respondWith(
            fetch(request)
                .then(response => {
                    // Si la respuesta es exitosa, actualizar cache
                    if (response.status === 200) {
                        const responseClone = response.clone();
                        caches.open(CACHE_NAME)
                            .then(cache => {
                                cache.put(request, responseClone);
                            });
                    }
                    return response;
                })
                .catch(() => {
                    console.log('[SW] Sin conexión, sirviendo desde cache:', request.url);
                    
                    // Intentar servir desde cache
                    return caches.match(request)
                        .then(response => {
                            if (response) {
                                return response;
                            }
                            
                            // Si no hay cache, mostrar página offline
                            return caches.match(OFFLINE_URL);
                        });
                })
        );
        return;
    }
    
    // Para peticiones POST (registrar abonos, préstamos, etc.)
    if (request.method === 'POST') {
        event.respondWith(
            fetch(request)
                .then(response => {
                    return response;
                })
                .catch(() => {
                    console.log('[SW] POST falló, guardando para sincronizar después');
                    
                    // Guardar en IndexedDB para sincronizar después
                    return saveForLaterSync(request)
                        .then(() => {
                            return new Response(
                                JSON.stringify({ 
                                    success: false, 
                                    message: 'Guardado para sincronizar cuando haya conexión',
                                    offline: true 
                                }), {
                                    status: 202, // Accepted
                                    headers: { 'Content-Type': 'application/json' }
                                }
                            );
                        });
                })
        );
        return;
    }
    
    // Para el resto de peticiones, intentar red primero
    event.respondWith(
        fetch(request)
            .catch(() => {
                console.log('[SW] Petición falló y no hay fallback:', request.url);
                return new Response('Sin conexión', { status: 503 });
            })
    );
});

// Función para guardar peticiones POST para sincronizar después
async function saveForLaterSync(request) {
    try {
        const formData = await request.formData();
        const data = {};
        
        for (let [key, value] of formData.entries()) {
            data[key] = value;
        }
        
        const pendingRequest = {
            url: request.url,
            method: request.method,
            data: data,
            timestamp: Date.now(),
            id: 'pending_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9)
        };
        
        // Guardar en IndexedDB
        return saveToIndexedDB('pendingRequests', pendingRequest);
        
    } catch (error) {
        console.error('[SW] Error guardando petición para sincronizar:', error);
        throw error;
    }
}

// Función auxiliar para IndexedDB
function saveToIndexedDB(storeName, data) {
    return new Promise((resolve, reject) => {
        const request = indexedDB.open('prestamos-offline-db', 1);
        
        request.onerror = () => reject(request.error);
        
        request.onupgradeneeded = () => {
            const db = request.result;
            
            if (!db.objectStoreNames.contains('pendingRequests')) {
                const store = db.createObjectStore('pendingRequests', { keyPath: 'id' });
                store.createIndex('timestamp', 'timestamp');
            }
            
            if (!db.objectStoreNames.contains('offlineData')) {
                const store = db.createObjectStore('offlineData', { keyPath: 'key' });
            }
        };
        
        request.onsuccess = () => {
            const db = request.result;
            const transaction = db.transaction([storeName], 'readwrite');
            const store = transaction.objectStore(storeName);
            
            const addRequest = store.add(data);
            
            addRequest.onsuccess = () => {
                console.log('[SW] Datos guardados en IndexedDB para sincronizar');
                resolve();
            };
            
            addRequest.onerror = () => reject(addRequest.error);
        };
    });
}

// Escuchar mensajes desde la aplicación
self.addEventListener('message', event => {
    if (event.data && event.data.type === 'SYNC_PENDING_REQUESTS') {
        console.log('[SW] Solicitada sincronización de peticiones pendientes');
        syncPendingRequests();
    }
    
    if (event.data && event.data.type === 'CHECK_UPDATE') {
        console.log('[SW] Verificando actualizaciones...');
        self.registration.update();
    }
});

// Sincronizar peticiones pendientes cuando vuelva la conexión
async function syncPendingRequests() {
    try {
        const pendingRequests = await getPendingRequests();
        
        for (const pendingRequest of pendingRequests) {
            try {
                const formData = new FormData();
                
                for (const [key, value] of Object.entries(pendingRequest.data)) {
                    formData.append(key, value);
                }
                
                const response = await fetch(pendingRequest.url, {
                    method: pendingRequest.method,
                    body: formData
                });
                
                if (response.ok) {
                    console.log('[SW] Petición sincronizada exitosamente:', pendingRequest.id);
                    await removePendingRequest(pendingRequest.id);
                    
                    // Notificar a la aplicación
                    self.clients.matchAll().then(clients => {
                        clients.forEach(client => {
                            client.postMessage({
                                type: 'SYNC_SUCCESS',
                                requestId: pendingRequest.id
                            });
                        });
                    });
                }
                
            } catch (syncError) {
                console.error('[SW] Error sincronizando petición:', pendingRequest.id, syncError);
            }
        }
        
    } catch (error) {
        console.error('[SW] Error durante sincronización:', error);
    }
}

// Obtener peticiones pendientes de IndexedDB
function getPendingRequests() {
    return new Promise((resolve, reject) => {
        const request = indexedDB.open('prestamos-offline-db', 1);
        
        request.onsuccess = () => {
            const db = request.result;
            const transaction = db.transaction(['pendingRequests'], 'readonly');
            const store = transaction.objectStore('pendingRequests');
            const getAllRequest = store.getAll();
            
            getAllRequest.onsuccess = () => {
                resolve(getAllRequest.result);
            };
            
            getAllRequest.onerror = () => reject(getAllRequest.error);
        };
        
        request.onerror = () => reject(request.error);
    });
}

// Eliminar petición pendiente de IndexedDB
function removePendingRequest(requestId) {
    return new Promise((resolve, reject) => {
        const request = indexedDB.open('prestamos-offline-db', 1);
        
        request.onsuccess = () => {
            const db = request.result;
            const transaction = db.transaction(['pendingRequests'], 'readwrite');
            const store = transaction.objectStore('pendingRequests');
            const deleteRequest = store.delete(requestId);
            
            deleteRequest.onsuccess = () => resolve();
            deleteRequest.onerror = () => reject(deleteRequest.error);
        };
        
        request.onerror = () => reject(request.error);
    });
}

// Log de estado
console.log('[SW] Service Worker del Sistema de Préstamos cargado exitosamente');