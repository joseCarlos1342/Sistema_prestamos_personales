/**
 * ============================================================================
 * PERFORMANCE OPTIMIZER - SISTEMA AVANZADO DE OPTIMIZACIÓN
 * ============================================================================
 *
 * Advanced performance optimization system
 * Integrates with design system and loading optimizations
 * Web Vitals monitoring and resource optimization
 */

class PerformanceOptimizer {
    constructor() {
        this.metrics = {
            loadTime: 0,
            domContentLoaded: 0,
            firstContentfulPaint: 0,
            largestContentfulPaint: 0,
            cumulativeLayoutShift: 0,
            firstInputDelay: 0,
            resourceLoadTime: new Map(),
            memoryUsage: null
        };

        this.thresholds = {
            loadTime: 3000,
            fcp: 1800,
            lcp: 2500,
            cls: 0.1,
            fid: 100
        };

        this.init();
    }

    /**
     * Initialize performance optimizer
     */
    init() {
        this.measureLoadingPerformance();
        this.optimizeCSSLoading();
        this.optimizeJSExecution();
        this.setupResourceHints();
        this.enableImageOptimizations();
        this.setupServiceWorkerOptimizations();
        this.startPerformanceMonitoring();
        this.integateWithLoadingSystem();
    }

    /**
     * Integrate with optimized loading system
     */
    integateWithLoadingSystem() {
        // Listen for loading events from LoadingManager
        document.addEventListener('loadingstart', (e) => {
            this.trackLoadingEvent(e.detail?.type || 'unknown', 'start');
        });

        document.addEventListener('loadingend', (e) => {
            this.trackLoadingEvent(e.detail?.type || 'unknown', 'end');
        });
    }

    /**
     * Track loading events for performance analysis
     */
    trackLoadingEvent(type, phase) {
        const timestamp = performance.now();
        const eventKey = `loading_${type}_${phase}`;

        if (!this.metrics.resourceLoadTime.has(eventKey)) {
            this.metrics.resourceLoadTime.set(eventKey, []);
        }

        this.metrics.resourceLoadTime.get(eventKey).push(timestamp);
    }

    /**
     * Measure comprehensive loading performance
     */
    measureLoadingPerformance() {
        window.addEventListener('load', () => {
            const navigation = performance.getEntriesByType('navigation')[0];
            if (navigation) {
                this.metrics.loadTime = navigation.loadEventEnd - navigation.loadEventStart;
                this.metrics.domContentLoaded = navigation.domContentLoadedEventEnd - navigation.domContentLoadedEventStart;
            }

            // Measure Web Vitals
            this.measureWebVitals();

            // Report metrics after measurement
            setTimeout(() => this.reportMetrics(), 1000);
        });
    }

    /**
     * Measure Core Web Vitals
     */
    measureWebVitals() {
        // First Contentful Paint
        const paintEntries = performance.getEntriesByType('paint');
        const fcp = paintEntries.find(entry => entry.name === 'first-contentful-paint');
        if (fcp) {
            this.metrics.firstContentfulPaint = fcp.startTime;
        }

        // Performance Observer for advanced metrics
        if ('PerformanceObserver' in window) {
            this.observeWebVitals();
        }
    }

    /**
     * Setup Web Vitals observers
     */
    observeWebVitals() {
        // Largest Contentful Paint
        try {
            if (PerformanceObserver.supportedEntryTypes &&
                PerformanceObserver.supportedEntryTypes.includes('largest-contentful-paint')) {
                const lcpObserver = new PerformanceObserver((entryList) => {
                    const entries = entryList.getEntries();
                    const lastEntry = entries[entries.length - 1];
                    this.metrics.largestContentfulPaint = lastEntry.startTime;
                });
                lcpObserver.observe({ entryTypes: ['largest-contentful-paint'] });
            }
        } catch (e) {
            console.warn('[PerformanceOptimizer] LCP not supported');
        }

        // Cumulative Layout Shift
        try {
            if (PerformanceObserver.supportedEntryTypes &&
                PerformanceObserver.supportedEntryTypes.includes('layout-shift')) {
                const clsObserver = new PerformanceObserver((entryList) => {
                    for (const entry of entryList.getEntries()) {
                        if (!entry.hadRecentInput) {
                            this.metrics.cumulativeLayoutShift += entry.value;
                        }
                    }
                });
                clsObserver.observe({ entryTypes: ['layout-shift'] });
            }
        } catch (e) {
            console.warn('[PerformanceOptimizer] CLS not supported');
        }

        // First Input Delay
        try {
            if (PerformanceObserver.supportedEntryTypes &&
                PerformanceObserver.supportedEntryTypes.includes('first-input')) {
                const fidObserver = new PerformanceObserver((entryList) => {
                    for (const entry of entryList.getEntries()) {
                        this.metrics.firstInputDelay = entry.processingStart - entry.startTime;
                    }
                });
                fidObserver.observe({ entryTypes: ['first-input'] });
            }
        } catch (e) {
            console.warn('[PerformanceOptimizer] FID not supported');
        }
    }

    /**
     * Optimize CSS loading with design system integration
     */
    optimizeCSSLoading() {
        this.inlineCriticalCSS();
        this.deferNonCriticalCSS();
        this.optimizeFontLoading();
        this.preloadDesignSystemAssets();
    }

    /**
     * Inline critical CSS aligned with design system
     */
    inlineCriticalCSS() {
        const criticalCSS = `
            /* Critical styles aligned with design system */
            :root {
                --color-primary: #3b82f6;
                --color-bg: #ffffff;
                --color-fg: #1f2937;
                --space-4: 1rem;
                --radius: 0.5rem;
                --z-overlay: 1000;
                --dur-base: 0.2s;
                --ease-standard: cubic-bezier(0.4, 0, 0.2, 1);
            }

            body {
                margin: 0;
                font-family: system-ui, -apple-system, 'Segoe UI', sans-serif;
                background: var(--color-bg);
                color: var(--color-fg);
                line-height: 1.6;
            }

            .loading-overlay {
                position: fixed;
                inset: 0;
                background: rgba(0, 0, 0, 0.7);
                z-index: var(--z-overlay);
                display: flex;
                align-items: center;
                justify-content: center;
                backdrop-filter: blur(3px);
            }

            .loading-spinner {
                background: var(--color-bg);
                padding: var(--space-4);
                border-radius: var(--radius);
                text-align: center;
                min-width: 200px;
            }

            .spinner-ring {
                width: 64px;
                height: 64px;
                margin: 0 auto var(--space-4);
                position: relative;
            }

            .spinner-ring div {
                position: absolute;
                width: 51px;
                height: 51px;
                margin: 6px;
                border: 6px solid var(--color-primary);
                border-radius: 50%;
                border-color: var(--color-primary) transparent transparent transparent;
                animation: spin-ring 1.2s cubic-bezier(0.5, 0, 0.5, 1) infinite;
            }

            @keyframes spin-ring {
                0% { transform: rotate(0deg); }
                100% { transform: rotate(360deg); }
            }

            /* Reduce motion for accessibility */
            @media (prefers-reduced-motion: reduce) {
                .spinner-ring div { animation: none; }
            }
        `;

        const style = document.createElement('style');
        style.textContent = criticalCSS;
        style.setAttribute('data-critical-css', 'true');
        document.head.insertBefore(style, document.head.firstChild);
    }

    /**
     * Defer non-critical CSS with updated paths
     */
    deferNonCriticalCSS() {
        const nonCriticalCSS = [
            '/static/css/components/charts.css',
            '/static/css/components/modals.css',
            '/static/css/components/theme-toggle.css'
        ];

        nonCriticalCSS.forEach(href => {
            this.loadCSSAsync(href);
        });
    }

    /**
     * Asynchronously load CSS
     */
    loadCSSAsync(href) {
        const link = document.createElement('link');
        link.rel = 'preload';
        link.as = 'style';
        link.href = href;

        link.onload = function () {
            this.onload = null;
            this.rel = 'stylesheet';
        };

        // Fallback for browsers that don't support preload
        link.onerror = function () {
            const fallbackLink = document.createElement('link');
            fallbackLink.rel = 'stylesheet';
            fallbackLink.href = href;
            document.head.appendChild(fallbackLink);
        };

        document.head.appendChild(link);
    }

    /**
     * Preload design system assets
     */
    preloadDesignSystemAssets() {
        const designSystemAssets = [
            '/static/css/core/_variables.css',
            '/static/css/core/_themes.css',
            '/static/css/components/buttons.css',
            '/static/css/components/forms.css'
        ];

        designSystemAssets.forEach(asset => {
            const link = document.createElement('link');
            link.rel = 'prefetch';
            link.href = asset;
            document.head.appendChild(link);
        });
    }

    /**
     * Optimize font loading with system font fallbacks
     */
    optimizeFontLoading() {
        // Preconnect to font services
        const fontConnections = [
            'https://fonts.googleapis.com',
            'https://fonts.gstatic.com'
        ];

        fontConnections.forEach(url => {
            const link = document.createElement('link');
            link.rel = 'preconnect';
            link.href = url;
            link.crossOrigin = 'anonymous';
            document.head.appendChild(link);
        });

        // Font display optimization
        const style = document.createElement('style');
        style.textContent = `
            @font-face {
                font-family: 'System Font';
                src: local('system-ui'), local('-apple-system'), local('Segoe UI');
                font-display: swap;
            }
        `;
        document.head.appendChild(style);
    }

    /**
     * Optimize JavaScript execution
     */
    optimizeJSExecution() {
        this.deferNonCriticalJS();
        this.implementModuleLoading();
        this.setupCodeSplitting();
    }

    /**
     * Defer non-critical JavaScript
     */
    deferNonCriticalJS() {
        const deferredScripts = [
            '/static/js/performance/lazy-loading.js'
        ];

        // Use requestIdleCallback for better performance
        const loadDeferredScripts = () => {
            deferredScripts.forEach(src => {
                this.loadScriptAsync(src);
            });
        };

        if ('requestIdleCallback' in window) {
            requestIdleCallback(loadDeferredScripts);
        } else {
            setTimeout(loadDeferredScripts, 100);
        }
    }

    /**
     * Implement modern module loading
     */
    implementModuleLoading() {
        const coreModules = new Map([
            ['loading', '/static/js/loading-manager.js'],
            ['validation', '/static/js/real-time-validation.js'],
            ['alerts', '/static/js/alerts.js']
        ]);

        window.loadModule = async (moduleName) => {
            const modulePath = coreModules.get(moduleName);
            if (!modulePath) {
                throw new Error(`Module '${moduleName}' not found`);
            }

            try {
                if (modulePath.endsWith('.mjs') || moduleName.includes('modern')) {
                    return await import(modulePath);
                } else {
                    return await this.loadScriptAsync(modulePath);
                }
            } catch (error) {
                // nosemgrep: javascript.browser.security.audit.console-log-format-string.console-log-format-string
                console.error(`[PerformanceOptimizer] Failed to load module '${moduleName}':`, error);
                throw error;
            }
        };
    }

    /**
     * Setup advanced code splitting
     */
    setupCodeSplitting() {
        // Code splitting disabled - modules don't exist yet
        console.log('📦 Code splitting: Disabled (no modules available)');
    }


    /**
     * Setup comprehensive resource hints
     */
    setupResourceHints() {
        const resourceHints = [
            { rel: 'dns-prefetch', href: '//fonts.googleapis.com' },
            { rel: 'dns-prefetch', href: '//fonts.gstatic.com' },
            { rel: 'preconnect', href: '/api', crossOrigin: true },
            { rel: 'prefetch', href: '/static/icons/icon-192x192.png' }
        ];

        resourceHints.forEach(hint => {
            const link = document.createElement('link');
            link.rel = hint.rel;
            link.href = hint.href;
            if (hint.crossOrigin) {
                link.crossOrigin = 'anonymous';
            }
            document.head.appendChild(link);
        });
    }

    /**
     * Enable advanced image optimizations
     */
    enableImageOptimizations() {
        this.implementNativeLazyLoading();
        this.addImagePlaceholders();
        this.optimizeImageFormats();
        this.setupIntersectionObserver();
    }

    /**
     * Implement native lazy loading with fallback
     */
    implementNativeLazyLoading() {
        const images = document.querySelectorAll('img[data-lazy-src]');

        if ('loading' in HTMLImageElement.prototype) {
            images.forEach(img => {
                img.loading = 'lazy';
                img.src = img.dataset.lazySrc;
                img.removeAttribute('data-lazy-src');
            });
        } else {
            // Fallback to Intersection Observer
            this.setupImageLazyLoading(images);
        }
    }

    /**
     * Setup Intersection Observer for image lazy loading
     */
    setupImageLazyLoading(images) {
        if ('IntersectionObserver' in window) {
            const imageObserver = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        const img = entry.target;
                        img.src = img.dataset.lazySrc;
                        img.removeAttribute('data-lazy-src');
                        imageObserver.unobserve(img);
                    }
                });
            }, {
                rootMargin: '50px 0px'
            });

            images.forEach(img => imageObserver.observe(img));
        }
    }

    /**
     * Setup intersection observer for performance tracking
     */
    setupIntersectionObserver() {
        if ('IntersectionObserver' in window) {
            const performanceObserver = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        const element = entry.target;
                        this.trackElementVisibility(element);
                    }
                });
            });

            // Observe key elements for performance tracking
            document.querySelectorAll('[data-track-visibility]').forEach(el => {
                performanceObserver.observe(el);
            });
        }
    }

    /**
     * Track element visibility for performance analysis
     */
    trackElementVisibility(element) {
        const elementName = element.dataset.trackVisibility || element.tagName.toLowerCase();
        const timestamp = performance.now();

        if (!this.metrics.resourceLoadTime.has('visibility')) {
            this.metrics.resourceLoadTime.set('visibility', new Map());
        }

        this.metrics.resourceLoadTime.get('visibility').set(elementName, timestamp);
    }

    /**
     * Generate optimized image placeholder
     */
    generateImagePlaceholder(width, height, text = 'Loading...') {
        const svg = `
            <svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">
                <defs>
                    <linearGradient id="grad" x1="0%" y1="0%" x2="100%" y2="100%">
                        <stop offset="0%" style="stop-color:#f0f0f0;stop-opacity:1" />
                        <stop offset="100%" style="stop-color:#e0e0e0;stop-opacity:1" />
                    </linearGradient>
                </defs>
                <rect width="100%" height="100%" fill="url(#grad)"/>
                <text x="50%" y="50%" text-anchor="middle" dy=".3em"
                      fill="#999" font-family="system-ui, sans-serif" font-size="14">
                    ${text}
                </text>
            </svg>
        `;
        return `data:image/svg+xml;base64,${btoa(svg)}`;
    }

    /**
     * Add responsive image placeholders
     */
    addImagePlaceholders() {
        document.querySelectorAll('img:not([src]):not([data-placeholder])').forEach(img => {
            const width = img.dataset.width || img.getAttribute('width') || 200;
            const height = img.dataset.height || img.getAttribute('height') || 150;

            img.src = this.generateImagePlaceholder(width, height);
            img.setAttribute('data-placeholder', 'true');
        });
    }

    /**
     * Optimize image formats with modern format detection
     */
    optimizeImageFormats() {
        const formatSupport = {
            avif: this.supportsImageFormat('avif'),
            webp: this.supportsImageFormat('webp')
        };

        if (formatSupport.avif || formatSupport.webp) {
            const preferredFormat = formatSupport.avif ? 'avif' : 'webp';
            this.replaceWithOptimizedImages(preferredFormat);
        }
    }

    /**
     * Detect image format support
     */
    supportsImageFormat(format) {
        const canvas = document.createElement('canvas');
        canvas.width = 1;
        canvas.height = 1;

        try {
            return canvas.toDataURL(`image/${format}`).indexOf(`image/${format}`) === 5;
        } catch (e) {
            return false;
        }
    }

    /**
     * Replace images with optimized formats
     */
    replaceWithOptimizedImages(format) {
        document.querySelectorAll('img[data-optimize]').forEach(img => {
            const originalSrc = img.src || img.dataset.src;
            if (!originalSrc) return;

            const optimizedSrc = originalSrc.replace(/\.(jpg|jpeg|png)$/i, `.${format}`);

            // Test if optimized version exists
            this.testImageExists(optimizedSrc).then(exists => {
                if (exists) {
                    img.src = optimizedSrc;
                }
            });
        });
    }

    /**
     * Test if image exists
     */
    testImageExists(src) {
        return new Promise((resolve) => {
            const img = new Image();
            img.onload = () => resolve(true);
            img.onerror = () => resolve(false);
            img.src = src;
        });
    }

    /**
     * Setup Service Worker optimizations
     */
    setupServiceWorkerOptimizations() {
        if ('serviceWorker' in navigator) {
            navigator.serviceWorker.ready.then(registration => {
                // Send performance metrics to Service Worker
                if (registration.active) {
                    registration.active.postMessage({
                        type: 'PERFORMANCE_METRICS',
                        metrics: this.getMetricsSnapshot()
                    });
                }
            }).catch(error => {
                console.warn('[PerformanceOptimizer] Service Worker not available:', error);
            });
        }
    }

    /**
     * Start comprehensive performance monitoring
     */
    startPerformanceMonitoring() {
        this.monitorResourceTiming();
        this.monitorLongTasks();
        this.setupMemoryMonitoring();
        this.monitorNetworkStatus();
    }

    /**
     * Monitor resource loading timing
     */
    monitorResourceTiming() {
        if ('PerformanceObserver' in window) {
            if (PerformanceObserver.supportedEntryTypes &&
                PerformanceObserver.supportedEntryTypes.includes('resource')) {

                const observer = new PerformanceObserver((list) => {
                    list.getEntries().forEach(entry => {
                        const duration = entry.duration;
                        const name = entry.name;

                        // Track slow resources (muted for user comfort, available as debug)
                        if (duration > 2000) { // Increased threshold to 2s
                            console.debug(`[PerformanceOptimizer] Slow resource: ${name} (${duration.toFixed(2)}ms)`);
                        }

                        this.metrics.resourceLoadTime.set(name, duration);
                    });
                });

                observer.observe({ entryTypes: ['resource'] });
            }
        }
    }

    /**
     * Monitor long tasks that block the main thread
     */
    monitorLongTasks() {
        if ('PerformanceObserver' in window) {
            try {
                // Check if longtask is supported
                if (PerformanceObserver.supportedEntryTypes &&
                    PerformanceObserver.supportedEntryTypes.includes('longtask')) {

                    const observer = new PerformanceObserver((list) => {
                        list.getEntries().forEach(entry => {
                            // Solo reportar tareas realmente problemáticas (>500ms)
                            if (entry.duration > 500) {
                                console.debug(`[PerformanceOptimizer] Blocking task detected: ${entry.duration.toFixed(2)}ms`);
                            }

                            // Track in metrics (pero solo las problemáticas)
                            if (entry.duration > 200) {
                                if (!this.metrics.resourceLoadTime.has('long_tasks')) {
                                    this.metrics.resourceLoadTime.set('long_tasks', []);
                                }
                                this.metrics.resourceLoadTime.get('long_tasks').push(entry.duration);
                            }
                        });
                    });

                    observer.observe({ entryTypes: ['longtask'] });
                }
            } catch (e) {
                console.warn('[PerformanceOptimizer] Long tasks monitoring not supported');
            }
        }
    }

    /**
     * Setup memory usage monitoring
     */
    setupMemoryMonitoring() {
        if ('memory' in performance) {
            const checkMemory = () => {
                const memInfo = performance.memory;
                this.metrics.memoryUsage = {
                    used: memInfo.usedJSHeapSize,
                    total: memInfo.totalJSHeapSize,
                    limit: memInfo.jsHeapSizeLimit,
                    timestamp: Date.now()
                };

                // Warn if memory usage is high
                const usagePercent = (memInfo.usedJSHeapSize / memInfo.jsHeapSizeLimit) * 100;
                if (usagePercent > 80) {
                    console.warn(`[PerformanceOptimizer] High memory usage: ${usagePercent.toFixed(1)}%`);
                    this.suggestMemoryOptimization();
                }
            };

            checkMemory();
            setInterval(checkMemory, 30000); // Every 30 seconds
        }
    }

    /**
     * Monitor network status for performance adjustments
     */
    monitorNetworkStatus() {
        if ('connection' in navigator) {
            const connection = navigator.connection;

            const updateNetworkStatus = () => {
                const networkInfo = {
                    effectiveType: connection.effectiveType,
                    downlink: connection.downlink,
                    rtt: connection.rtt,
                    saveData: connection.saveData
                };

                // Adjust performance based on network
                this.adaptToNetworkConditions(networkInfo);
            };

            connection.addEventListener('change', updateNetworkStatus);
            updateNetworkStatus(); // Initial check
        }
    }

    /**
     * Adapt performance optimizations based on network conditions
     */
    adaptToNetworkConditions(networkInfo) {
        if (networkInfo.saveData || networkInfo.effectiveType === 'slow-2g') {
            // Reduce image quality, defer more resources
            console.log('[PerformanceOptimizer] Data saver mode detected, optimizing...');
            this.enableDataSaverMode();
        }
    }

    /**
     * Enable data saver optimizations
     */
    enableDataSaverMode() {
        // Reduce image quality
        document.querySelectorAll('img').forEach(img => {
            if (img.dataset.lowRes) {
                img.src = img.dataset.lowRes;
            }
        });

        // Defer more resources
        document.querySelectorAll('link[rel="prefetch"]').forEach(link => {
            link.remove();
        });
    }

    /**
     * Suggest memory optimization strategies
     */
    suggestMemoryOptimization() {
        // Clean up unused resources
        if (window.Loading && typeof window.Loading.cleanup === 'function') {
            window.Loading.cleanup();
        }

        // Request garbage collection if available
        if (window.gc) {
            window.gc();
        }
    }

    /**
     * Load script asynchronously
     */
    loadScriptAsync(src) {
        return new Promise((resolve, reject) => {
            const script = document.createElement('script');
            script.src = src;
            script.async = true;

            script.onload = () => resolve(script);
            script.onerror = () => reject(new Error(`Failed to load script: ${src}`));

            document.head.appendChild(script);
        });
    }

    /**
     * Get current metrics snapshot
     */
    getMetricsSnapshot() {
        return {
            ...this.metrics,
            resourceLoadTime: Object.fromEntries(this.metrics.resourceLoadTime),
            timestamp: Date.now()
        };
    }

    /**
     * Report performance metrics
     */
    reportMetrics() {
        const report = this.getPerformanceReport();

        if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
            console.group('🚀 Performance Report');
            console.table(report.metrics);
            console.log('Recommendations:', report.recommendations);
            console.log('Browser Support:', report.browserSupport);
            console.groupEnd();
        }
    }

    /**
     * Get comprehensive performance report
     */
    getPerformanceReport() {
        return {
            metrics: this.getMetricsSnapshot(),
            recommendations: this.getOptimizationRecommendations(),
            browserSupport: this.getBrowserCapabilities(),
            webVitalsScore: this.calculateWebVitalsScore()
        };
    }

    /**
     * Calculate Web Vitals score
     */
    calculateWebVitalsScore() {
        let score = 0;
        let total = 0;

        // FCP scoring
        if (this.metrics.firstContentfulPaint > 0) {
            score += this.metrics.firstContentfulPaint <= this.thresholds.fcp ? 25 : 0;
            total += 25;
        }

        // LCP scoring
        if (this.metrics.largestContentfulPaint > 0) {
            score += this.metrics.largestContentfulPaint <= this.thresholds.lcp ? 25 : 0;
            total += 25;
        }

        // CLS scoring
        if (this.metrics.cumulativeLayoutShift >= 0) {
            score += this.metrics.cumulativeLayoutShift <= this.thresholds.cls ? 25 : 0;
            total += 25;
        }

        // FID scoring
        if (this.metrics.firstInputDelay >= 0) {
            score += this.metrics.firstInputDelay <= this.thresholds.fid ? 25 : 0;
            total += 25;
        }

        return total > 0 ? Math.round((score / total) * 100) : 0;
    }

    /**
     * Get optimization recommendations
     */
    getOptimizationRecommendations() {
        const recommendations = [];

        if (this.metrics.loadTime > this.thresholds.loadTime) {
            recommendations.push({
                type: 'critical',
                message: `Load time (${this.metrics.loadTime}ms) exceeds threshold (${this.thresholds.loadTime}ms)`,
                suggestion: 'Consider reducing resource sizes and implementing more aggressive caching'
            });
        }

        if (this.metrics.firstContentfulPaint > this.thresholds.fcp) {
            recommendations.push({
                type: 'warning',
                message: `First Contentful Paint (${this.metrics.firstContentfulPaint}ms) can be improved`,
                suggestion: 'Optimize critical rendering path and reduce blocking resources'
            });
        }

        if (this.metrics.cumulativeLayoutShift > this.thresholds.cls) {
            recommendations.push({
                type: 'warning',
                message: `Cumulative Layout Shift (${this.metrics.cumulativeLayoutShift}) exceeds threshold`,
                suggestion: 'Add size attributes to images and reserve space for dynamic content'
            });
        }

        const slowResources = Array.from(this.metrics.resourceLoadTime.entries())
            .filter(([_, duration]) => duration > 1000)
            .length;

        if (slowResources > 5) {
            recommendations.push({
                type: 'info',
                message: `${slowResources} slow-loading resources detected`,
                suggestion: 'Consider bundling, compression, or CDN optimization'
            });
        }

        return recommendations;
    }

    /**
     * Get browser capabilities
     */
    getBrowserCapabilities() {
        return {
            serviceWorker: 'serviceWorker' in navigator,
            intersectionObserver: 'IntersectionObserver' in window,
            performanceObserver: 'PerformanceObserver' in window,
            webp: this.supportsImageFormat('webp'),
            avif: this.supportsImageFormat('avif'),
            lazyLoading: 'loading' in HTMLImageElement.prototype,
            connection: 'connection' in navigator,
            memory: 'memory' in performance,
            requestIdleCallback: 'requestIdleCallback' in window
        };
    }
}

// Initialize performance optimizer
const performanceOptimizer = new PerformanceOptimizer();

// Global API
window.Performance = {
    getReport: () => performanceOptimizer.getPerformanceReport(),
    getMetrics: () => performanceOptimizer.getMetricsSnapshot(),
    loadModule: (name) => window.loadModule(name),
    loadFeature: (name) => window.loadFeature(name),
    getBrowserSupport: () => performanceOptimizer.getBrowserCapabilities()
};

// Initialize when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
        console.log('🚀 Performance Optimizer initialized with design system integration');
    });
} else {
    console.log('🚀 Performance Optimizer initialized with design system integration');
}

// Export for module systems
if (typeof module !== 'undefined' && module.exports) {
    module.exports = PerformanceOptimizer;
}