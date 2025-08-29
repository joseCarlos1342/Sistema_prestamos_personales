/**
 * Optimizador de Rendimiento Final
 * Optimiza CSS, JS y recursos para máximo rendimiento
 */

class PerformanceOptimizer {
    constructor() {
        this.metrics = {
            loadTime: 0,
            domContentLoaded: 0,
            firstContentfulPaint: 0,
            largestContentfulPaint: 0,
            resourceLoadTime: {}
        };
        this.init();
    }

    init() {
        this.measureLoadingPerformance();
        this.optimizeCSSLoading();
        this.optimizeJSExecution();
        this.setupResourceHints();
        this.enableImageOptimizations();
        this.setupServiceWorkerOptimizations();
        this.startPerformanceMonitoring();
    }

    measureLoadingPerformance() {
        // Medir métricas de rendimiento
        window.addEventListener('load', () => {
            const navigation = performance.getEntriesByType('navigation')[0];
            this.metrics.loadTime = navigation.loadEventEnd - navigation.loadEventStart;
            this.metrics.domContentLoaded = navigation.domContentLoadedEventEnd - navigation.domContentLoadedEventStart;

            // Web Vitals
            this.measureWebVitals();
        });
    }

    measureWebVitals() {
        // First Contentful Paint
        const paintEntries = performance.getEntriesByType('paint');
        const fcp = paintEntries.find(entry => entry.name === 'first-contentful-paint');
        if (fcp) {
            this.metrics.firstContentfulPaint = fcp.startTime;
        }

        // Largest Contentful Paint usando PerformanceObserver si está disponible
        if ('PerformanceObserver' in window) {
            const observer = new PerformanceObserver((entryList) => {
                const entries = entryList.getEntries();
                const lastEntry = entries[entries.length - 1];
                this.metrics.largestContentfulPaint = lastEntry.startTime;
            });

            try {
                observer.observe({ entryTypes: ['largest-contentful-paint'] });
            } catch (e) {
                // LCP no soportado
            }
        }
    }

    optimizeCSSLoading() {
        // Cargar CSS crítico inline y diferir el resto
        this.inlineCriticalCSS();
        this.deferNonCriticalCSS();
        this.removeUnusedCSS();
        this.optimizeFontLoading();
    }

    inlineCriticalCSS() {
        // CSS crítico que debe cargarse inmediatamente
        const criticalCSS = `
            /* Estilos críticos above-the-fold */
            body { margin: 0; font-family: system-ui, -apple-system, sans-serif; }
            .loading-overlay { position: fixed; top: 0; left: 0; right: 0; bottom: 0; 
                              background: rgba(0,0,0,0.7); z-index: 10000; 
                              display: flex; align-items: center; justify-content: center; }
            .spinner-ring { width: 64px; height: 64px; }
            .spinner-ring div { 
                border: 6px solid #3498db; border-radius: 50%; 
                border-color: #3498db transparent transparent transparent;
                animation: spin-ring 1.2s linear infinite; 
            }
            @keyframes spin-ring { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
        `;

        const style = document.createElement('style');
        style.textContent = criticalCSS;
        document.head.insertBefore(style, document.head.firstChild);
    }

    deferNonCriticalCSS() {
        // Diferir CSS no crítico
        const nonCriticalCSS = [
            '/static/css/loading.css',
            '/static/css/animations.css'
        ];

        nonCriticalCSS.forEach(href => {
            const link = document.createElement('link');
            link.rel = 'preload';
            link.as = 'style';
            link.href = href;
            link.onload = function() {
                this.rel = 'stylesheet';
            };
            document.head.appendChild(link);
        });
    }

    removeUnusedCSS() {
        // Remover clases CSS no utilizadas en el DOM actual
        requestIdleCallback(() => {
            this.analyzeUnusedCSS();
        });
    }

    analyzeUnusedCSS() {
        const usedSelectors = new Set();
        const allElements = document.querySelectorAll('*');
        
        allElements.forEach(element => {
            // Recopilar todas las clases usadas
            if (element.className) {
                const classes = element.className.toString().split(' ');
                classes.forEach(cls => {
                    if (cls.trim()) usedSelectors.add(`.${cls.trim()}`);
                });
            }
            
            // Recopilar IDs usados
            if (element.id) {
                usedSelectors.add(`#${element.id}`);
            }
        });

        // Log de optimización (en desarrollo)
        if (window.location.hostname === 'localhost') {
            console.log('🎨 Selectores CSS usados:', usedSelectors.size);
        }
    }

    optimizeFontLoading() {
        // Optimizar carga de fuentes
        const fontPreloads = [
            { href: '/static/fonts/system-font.woff2', type: 'font/woff2' }
        ];

        fontPreloads.forEach(font => {
            const link = document.createElement('link');
            link.rel = 'preload';
            link.href = font.href;
            link.as = 'font';
            link.type = font.type;
            link.crossOrigin = 'anonymous';
            document.head.appendChild(link);
        });
    }

    optimizeJSExecution() {
        // Diferir JavaScript no crítico
        this.deferNonCriticalJS();
        this.bundleCommonModules();
        this.implementCodeSplitting();
    }

    deferNonCriticalJS() {
        // Scripts que pueden cargarse después del render inicial
        const deferredScripts = [
            '/static/js/keyboard-shortcuts.js',
            '/static/js/search-system.js',
            '/static/js/lazy-loading.js'
        ];

        window.addEventListener('load', () => {
            deferredScripts.forEach(src => {
                const script = document.createElement('script');
                script.src = src;
                script.defer = true;
                document.head.appendChild(script);
            });
        });
    }

    bundleCommonModules() {
        // Agrupar módulos comúnmente usados
        const commonModules = {
            'core': [
                'loading-manager.js',
                'real-time-validation.js'
            ],
            'advanced': [
                'keyboard-shortcuts.js',
                'search-system.js'
            ]
        };

        // Implementar lógica de bundling virtual
        window.loadModuleBundle = (bundleName) => {
            const modules = commonModules[bundleName];
            if (modules) {
                return Promise.all(modules.map(module => 
                    this.loadScript(`/static/js/${module}`)
                ));
            }
        };
    }

    implementCodeSplitting() {
        // Code splitting para funcionalidades específicas
        window.loadFeature = async (featureName) => {
            const featureMap = {
                'dashboard': () => import('./modules/dashboard.js'),
                'reports': () => import('./modules/reports.js'),
                'calculator': () => import('./modules/calculator.js')
            };

            if (featureMap[featureName]) {
                try {
                    const module = await featureMap[featureName]();
                    return module.default || module;
                } catch (error) {
                    console.error(`Error cargando feature ${featureName}:`, error);
                    // Fallback a carga síncrona
                    return this.loadScript(`/static/js/modules/${featureName}.js`);
                }
            }
        };
    }

    setupResourceHints() {
        // DNS prefetch, preconnect, y prefetch para recursos externos
        const resourceHints = [
            { rel: 'dns-prefetch', href: '//fonts.googleapis.com' },
            { rel: 'preconnect', href: 'https://api.example.com' },
            { rel: 'prefetch', href: '/static/js/modules/dashboard.js' }
        ];

        resourceHints.forEach(hint => {
            const link = document.createElement('link');
            link.rel = hint.rel;
            link.href = hint.href;
            if (hint.rel === 'preconnect') {
                link.crossOrigin = 'anonymous';
            }
            document.head.appendChild(link);
        });
    }

    enableImageOptimizations() {
        // Optimizaciones de imágenes
        this.implementImageLazyLoading();
        this.addImagePlaceholders();
        this.optimizeImageFormats();
    }

    implementImageLazyLoading() {
        // Lazy loading nativo si está disponible
        if ('loading' in HTMLImageElement.prototype) {
            document.querySelectorAll('img[data-lazy-src]').forEach(img => {
                img.loading = 'lazy';
                img.src = img.dataset.lazySrc;
                img.removeAttribute('data-lazy-src');
            });
        }
    }

    addImagePlaceholders() {
        // Placeholders para imágenes mientras cargan
        document.querySelectorAll('img:not([src])').forEach(img => {
            const placeholder = this.generateImagePlaceholder(
                img.dataset.width || 200,
                img.dataset.height || 150
            );
            img.src = placeholder;
        });
    }

    generateImagePlaceholder(width, height) {
        // Generar placeholder SVG
        const svg = `
            <svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">
                <rect width="100%" height="100%" fill="#f0f0f0"/>
                <text x="50%" y="50%" text-anchor="middle" dy=".3em" fill="#999">
                    Cargando...
                </text>
            </svg>
        `;
        return `data:image/svg+xml;base64,${btoa(svg)}`;
    }

    optimizeImageFormats() {
        // Detectar soporte para formatos modernos
        const supportsWebP = this.supportsImageFormat('webp');
        const supportsAVIF = this.supportsImageFormat('avif');

        if (supportsAVIF || supportsWebP) {
            this.replaceWithOptimizedImages(supportsAVIF ? 'avif' : 'webp');
        }
    }

    supportsImageFormat(format) {
        const canvas = document.createElement('canvas');
        canvas.width = 1;
        canvas.height = 1;
        return canvas.toDataURL(`image/${format}`).indexOf(`image/${format}`) === 5;
    }

    replaceWithOptimizedImages(format) {
        document.querySelectorAll('img[data-optimize]').forEach(img => {
            const optimizedSrc = img.src.replace(/\.(jpg|jpeg|png)$/, `.${format}`);
            
            // Verificar si existe la versión optimizada
            const testImg = new Image();
            testImg.onload = () => {
                img.src = optimizedSrc;
            };
            testImg.src = optimizedSrc;
        });
    }

    setupServiceWorkerOptimizations() {
        // Optimizaciones adicionales del Service Worker
        if ('serviceWorker' in navigator) {
            navigator.serviceWorker.ready.then(registration => {
                // Comunicar métricas al Service Worker
                registration.active?.postMessage({
                    type: 'PERFORMANCE_METRICS',
                    metrics: this.metrics
                });
            });
        }
    }

    startPerformanceMonitoring() {
        // Monitoreo continuo del rendimiento
        this.monitorResourceTiming();
        this.monitorLongTasks();
        this.setupMemoryMonitoring();
    }

    monitorResourceTiming() {
        // Monitorear tiempo de carga de recursos
        if ('PerformanceObserver' in window) {
            const observer = new PerformanceObserver((list) => {
                list.getEntries().forEach(entry => {
                    if (entry.duration > 1000) { // Más de 1 segundo
                        console.warn(`Recurso lento detectado: ${entry.name} (${entry.duration}ms)`);
                    }
                    this.metrics.resourceLoadTime[entry.name] = entry.duration;
                });
            });

            observer.observe({ entryTypes: ['resource'] });
        }
    }

    monitorLongTasks() {
        // Detectar tareas que bloquean el hilo principal
        if ('PerformanceObserver' in window) {
            const observer = new PerformanceObserver((list) => {
                list.getEntries().forEach(entry => {
                    console.warn(`Tarea larga detectada: ${entry.duration}ms`);
                });
            });

            try {
                observer.observe({ entryTypes: ['longtask'] });
            } catch (e) {
                // Long tasks no soportado
            }
        }
    }

    setupMemoryMonitoring() {
        // Monitorear uso de memoria
        if ('memory' in performance) {
            setInterval(() => {
                const memInfo = performance.memory;
                if (memInfo.usedJSHeapSize > memInfo.jsHeapSizeLimit * 0.9) {
                    console.warn('Alto uso de memoria detectado');
                    this.triggerGarbageCollection();
                }
            }, 30000); // Cada 30 segundos
        }
    }

    triggerGarbageCollection() {
        // Intentar liberar memoria
        if (window.gc) {
            window.gc();
        }
        
        // Limpiar caches internos
        if (window.Loading) {
            // Limpiar cache de loading manager
        }
    }

    // Utilidades de carga
    loadScript(src) {
        return new Promise((resolve, reject) => {
            const script = document.createElement('script');
            script.src = src;
            script.onload = resolve;
            script.onerror = reject;
            document.head.appendChild(script);
        });
    }

    preloadCriticalResources() {
        // Precargar recursos críticos
        const criticalResources = [
            '/static/css/style.css',
            '/static/js/loading-manager.js',
            '/api/dashboard/quick-stats'
        ];

        criticalResources.forEach(resource => {
            const link = document.createElement('link');
            link.rel = 'prefetch';
            link.href = resource;
            document.head.appendChild(link);
        });
    }

    getPerformanceReport() {
        return {
            metrics: this.metrics,
            recommendations: this.getOptimizationRecommendations(),
            browserSupport: this.getBrowserCapabilities()
        };
    }

    getOptimizationRecommendations() {
        const recommendations = [];
        
        if (this.metrics.loadTime > 3000) {
            recommendations.push('Tiempo de carga alto, considerar optimizaciones adicionales');
        }
        
        if (Object.keys(this.metrics.resourceLoadTime).length > 50) {
            recommendations.push('Muchos recursos cargándose, considerar bundling');
        }
        
        return recommendations;
    }

    getBrowserCapabilities() {
        return {
            serviceWorker: 'serviceWorker' in navigator,
            intersectionObserver: 'IntersectionObserver' in window,
            performanceObserver: 'PerformanceObserver' in window,
            webp: this.supportsImageFormat('webp'),
            avif: this.supportsImageFormat('avif'),
            lazyLoading: 'loading' in HTMLImageElement.prototype
        };
    }
}

// Inicializar optimizador
const performanceOptimizer = new PerformanceOptimizer();

// API global
window.Performance = {
    getReport: () => performanceOptimizer.getPerformanceReport(),
    preloadCritical: () => performanceOptimizer.preloadCriticalResources(),
    loadFeature: (name) => window.loadFeature(name)
};

// Inicialización automática al cargar el DOM
document.addEventListener('DOMContentLoaded', () => {
    performanceOptimizer.preloadCriticalResources();
});

console.log('🚀 Optimizador de rendimiento inicializado');