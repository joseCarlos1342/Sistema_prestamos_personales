/**
 * ============================================================================
 * GSAP PREMIUM ANIMATIONS - Sistema de Préstamos
 * ============================================================================
 * 
 * Animaciones premium usando GSAP para:
 * - Entrance animations con stagger para cards
 * - Counter animations para valores monetarios
 * - Page transitions suaves
 * - Hover effects avanzados
 * - Modal animations premium
 * 
 * ============================================================================
 */

(function() {
  'use strict';

  // Verificar si GSAP está disponible
  if (typeof gsap === 'undefined') {
    console.warn('[GSAP Premium] GSAP no está cargado. Las animaciones premium no estarán disponibles.');
    // Fallback: Mostrar elementos críticos
    document.querySelectorAll('.summary-card, .loan-mobile-card, .card-premium').forEach(el => {
      el.style.opacity = '1';
      el.style.transform = 'none';
      if (el.classList.contains('summary-card')) el.style.visibility = 'visible';
    });
    return;
  }

  // Configuración global
  const CONFIG = {
    defaultDuration: 0.8,
    defaultEase: 'power3.out',
    staggerDelay: 0.1,
    respectReducedMotion: true
  };

  // Verificar preferencia de movimiento reducido
  const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  if (prefersReducedMotion && CONFIG.respectReducedMotion) {
    console.log('[GSAP Premium] Animaciones desactivadas por preferencia del usuario.');
    // Mostrar elementos inmediatamente sin animación
    document.querySelectorAll('.gsap-fade-in, .summary-card, .card-premium, .loan-mobile-card').forEach(el => {
      el.style.opacity = '1';
      el.style.transform = 'none';
    });
    return;
  }

  /**
   * Animación de entrada para cards del dashboard con stagger - PREMIUM ENHANCED
   */
  function animateSummaryCards() {
    const cards = document.querySelectorAll('.summary-card, .card-info, .kpi-card');
    
    if (cards.length === 0) return;

    // Set initial state - cleaner starting point
    gsap.set(cards, { 
      opacity: 0, 
      y: 20, // Less drastic than 60
      scale: 0.98 // Subtle scale
    });

    // Main entrance timeline
    const tl = gsap.timeline();

    // Animate in with stagger
    tl.to(cards, {
      opacity: 1,
      y: 0,
      scale: 1,
      duration: 0.7,
      stagger: 0.1,
      ease: 'back.out(1.2)',
      clearProps: 'transform'
    });
  }

  /**
   * Animación de contador para valores monetarios
   */
  function animateCounters() {
    const valueElements = document.querySelectorAll('.card-value, .card-valor, .value-premium, .kpi-card__value, .kpi-value');
    
    valueElements.forEach(el => {
      // Avoid re-animating or running into issues on DOM updates
      if (el.dataset.animated === 'true') return;
      el.dataset.animated = 'true';

      const text = el.textContent.trim();
      
      // Match negative signs, digits, commas and periods
      const numericMatch = text.match(/-?[\d,]+\.?\d*/);
      
      if (!numericMatch) return;
      
      const rawNumberStr = numericMatch[0];
      
      // Clean string to get valid float: remove commas
      const cleanNumberStr = rawNumberStr.replace(/,/g, '');
      const targetValue = parseFloat(cleanNumberStr);
      
      if (isNaN(targetValue)) return;
      
      const prefix = text.substring(0, text.indexOf(rawNumberStr));
      const suffix = text.substring(text.indexOf(rawNumberStr) + rawNumberStr.length);
      const hasDecimals = rawNumberStr.includes('.');
      
      // Determinar decimales exactos
      let fractionDigits = 0;
      if (hasDecimals) {
          const parts = rawNumberStr.split('.');
          if (parts.length > 1) {
              fractionDigits = parts[1].length;
          }
      }

      // Default a 2 si es dinero general, sino lo que tenga
      if (hasDecimals && fractionDigits === 0) fractionDigits = 2;

      // Crear objeto para animar
      const counter = { value: 0 };
      
      gsap.to(counter, {
        value: targetValue,
        duration: 2.0, // Un poco más lento para mejor efecto premium
        ease: 'power3.out',
        onUpdate: function() {
          let displayValue;
          if (hasDecimals) {
            displayValue = counter.value.toLocaleString('en-US', {
              minimumFractionDigits: fractionDigits,
              maximumFractionDigits: fractionDigits
            });
          } else {
            displayValue = Math.round(counter.value).toLocaleString('en-US');
          }
          
          el.textContent = prefix + displayValue + suffix;
        }
      });
    });
  }

  /**
   * Animación de entrada para tablas - PREMIUM ENHANCED
   */
  function animateTableRows() {
    const rows = document.querySelectorAll('.modern-table tbody tr');
    const tableSection = document.querySelector('.table-section');
    
    if (rows.length === 0) return;

    // Animate table section container first
    if (tableSection) {
      gsap.from(tableSection, {
        opacity: 0,
        y: 40,
        scale: 1,
        duration: 0.7,
        ease: 'power3.out',
        delay: 0.2
      });
    }

    // Set initial state for rows
    gsap.set(rows, { 
      opacity: 0, 
      x: -30,
      backgroundColor: 'hsla(217, 91%, 60%, 0.05)'
    });

    // Animate rows with cascade effect
    gsap.to(rows, {
      opacity: 1,
      x: 0,
      backgroundColor: 'transparent',
      duration: 0.6,
      stagger: 0.06,
      ease: 'power2.out',
      delay: 0.5
    });
  }

  /**
   * Animación de entrada para filter section - NEW
   */
  function animateFilterSection() {
    const filterWrapper = document.querySelector('.filter-wrapper, .filtro-panel');
    const filterInputs = document.querySelectorAll('.filter-input, .filter-select');
    const filterButtons = document.querySelectorAll('.btn-filter, .btn-clear');
    
    if (!filterWrapper && filterInputs.length === 0) return;

    // Animate wrapper
    if (filterWrapper) {
      gsap.from(filterWrapper, {
        opacity: 0,
        y: -20,
        duration: 0.5,
        ease: 'power2.out',
        delay: 0.1
      });
    }

    // Animate inputs with stagger
    if (filterInputs.length > 0) {
      gsap.from(filterInputs, {
        opacity: 0,
        y: 15,
        scale: 0.98,
        duration: 0.4,
        stagger: 0.05,
        ease: 'power2.out',
        delay: 0.2
      });
    }

    // Animate buttons
    if (filterButtons.length > 0) {
      gsap.from(filterButtons, {
        opacity: 0,
        scale: 0.9,
        duration: 0.4,
        stagger: 0.08,
        ease: 'back.out(1.5)',
        delay: 0.4
      });
    }
  }

  /**
   * Animación de entrada para mobile cards
   */
  function animateMobileCards() {
    const cards = document.querySelectorAll('.loan-mobile-card');
    
    if (cards.length === 0) return;

    gsap.set(cards, { 
      opacity: 0, 
      y: 30 
    });

    gsap.to(cards, {
      opacity: 1,
      y: 0,
      duration: 0.6,
      stagger: 0.08,
      ease: 'power2.out'
    });
  }

  /**
   * Animación del header de página
   */
  function animatePageHeader() {
    const header = document.querySelector('.page-header, .premium-header-layout');
    
    if (!header) return;

    gsap.from(header, {
      opacity: 0,
      y: -30,
      duration: 0.6,
      ease: 'power3.out',
      onComplete: () => {
        gsap.set(header, { clearProps: 'all' });
      }
    });
  }

  /**
   * Animación genérica para elementos marcados como .animate-in
   */
  function animateGenericIn() {
    const elements = document.querySelectorAll('.animate-in');
    
    if (elements.length === 0) return;

    // Set initial state
    gsap.set(elements, { 
      opacity: 0, 
      y: 20 
    });

    // Staggered entrance
    gsap.to(elements, {
      opacity: 1,
      y: 0,
      duration: 0.8,
      stagger: 0.1,
      ease: 'power3.out',
      delay: 0.2
    });
  }

  /**
   * Hover effects premium para cards
   */
  function setupCardHoverEffects() {
    const cards = document.querySelectorAll('.summary-card, .card-premium, .card-info, .kpi-card');
    
    cards.forEach(card => {
      // Skip if it has the exclusion class
      if (card.classList.contains('no-hover-animation')) return;

      // Crear timeline para hover
      const hoverTl = gsap.timeline({ paused: true });
      
      hoverTl.to(card, {
        y: -8,
        scale: 1.02,
        duration: 0.3,
        ease: 'power2.out'
      });

      // Add glow effect
      const icon = card.querySelector('.card-icon, .icon-premium');
      if (icon) {
        hoverTl.to(icon, {
          scale: 1.1,
          rotation: 5,
          duration: 0.3,
          ease: 'power2.out'
        }, 0);
      }

      card.addEventListener('mouseenter', () => hoverTl.play());
      card.addEventListener('mouseleave', () => hoverTl.reverse());
    });
  }

  /**
   * Animación de botones con ripple effect
   */
  function setupButtonEffects() {
    const buttons = document.querySelectorAll('.btn-primary, .btn-secondary, .btn-registrar');
    
    buttons.forEach(btn => {
      btn.addEventListener('click', function(e) {
        // Create ripple element
        const ripple = document.createElement('span');
        ripple.style.cssText = `
          position: absolute;
          border-radius: 50%;
          background: rgba(255,255,255,0.4);
          pointer-events: none;
          transform: scale(0);
        `;
        
        const rect = this.getBoundingClientRect();
        const size = Math.max(rect.width, rect.height) * 2;
        ripple.style.width = ripple.style.height = size + 'px';
        ripple.style.left = (e.clientX - rect.left - size/2) + 'px';
        ripple.style.top = (e.clientY - rect.top - size/2) + 'px';
        
        this.style.position = 'relative';
        this.style.overflow = 'hidden';
        this.appendChild(ripple);
        
        gsap.to(ripple, {
          scale: 1,
          opacity: 0,
          duration: 0.6,
          ease: 'power2.out',
          onComplete: () => ripple.remove()
        });
      });
    });
  }

  /**
   * Success feedback animation
   */
  window.gsapSuccessFeedback = function(element) {
    if (!element) return;
    
    gsap.timeline()
      .to(element, {
        scale: 1.05,
        duration: 0.15,
        ease: 'power2.out'
      })
      .to(element, {
        scale: 1,
        duration: 0.3,
        ease: 'elastic.out(1, 0.5)'
      })
      .to(element, {
        boxShadow: '0 0 0 4px hsla(158, 64%, 52%, 0.4)',
        duration: 0.2
      }, 0)
      .to(element, {
        boxShadow: '0 0 0 0px hsla(158, 64%, 52%, 0)',
        duration: 0.4,
        delay: 0.2
      });
  };

  /**
   * Modal animations
   */
  function setupModalAnimations() {
    // Observar modals que se abren
    const observer = new MutationObserver((mutations) => {
      mutations.forEach((mutation) => {
        if (mutation.type === 'attributes' && mutation.attributeName === 'class') {
          const modal = mutation.target;
          if (modal.classList.contains('active') || modal.hasAttribute('data-state') && modal.getAttribute('data-state') === 'open') {
            animateModalOpen(modal);
          }
        }
      });
    });

    document.querySelectorAll('.modal').forEach(modal => {
      observer.observe(modal, { attributes: true });
    });
  }

  function animateModalOpen(modal) {
    const content = modal.querySelector('.modal__content');
    if (!content) return;

    gsap.fromTo(content, 
      {
        opacity: 0,
        scale: 0.9,
        y: 30
      },
      {
        opacity: 1,
        scale: 1,
        y: 0,
        duration: 0.4,
        ease: 'back.out(1.7)'
      }
    );
  }

  /**
   * Scroll-triggered animations (si ScrollTrigger está disponible)
   */
  function setupScrollAnimations() {
    if (typeof ScrollTrigger === 'undefined') return;

    gsap.registerPlugin(ScrollTrigger);

    // Animate sections on scroll
    const sections = document.querySelectorAll('.section-animate');
    
    sections.forEach(section => {
      gsap.from(section, {
        scrollTrigger: {
          trigger: section,
          start: 'top 80%',
          toggleActions: 'play none none none'
        },
        opacity: 0,
        y: 50,
        duration: 0.8,
        ease: 'power3.out'
      });
    });
  }

  /**
   * Loader/transition de página
   */
  function pageTransitionIn() {
    const tl = gsap.timeline();
    
    tl.to('.page-loading-overlay', {
      opacity: 0,
      duration: 0.3,
      onComplete: function() {
        const overlay = document.querySelector('.page-loading-overlay');
        if (overlay) overlay.style.display = 'none';
      }
    });

    return tl;
  }

  /**
   * Inicialización
   */
  function init() {
    // Esperar a que el DOM esté listo
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', runAnimations);
    } else {
      runAnimations();
    }
  }

  function runAnimations() {
    // Pequeño delay para asegurar que CSS está aplicado
    requestAnimationFrame(() => {
      // animatePageHeader(); // Disabled to avoid opacity/blur issues on H1
      
      // Filter section
      animateFilterSection();
      
      // Summary cards
      animateSummaryCards();
      
      // Counter animations (con delay)
      setTimeout(animateCounters, 300);
      
      // Table rows
      animateTableRows();
      
      // Mobile cards
      animateMobileCards();

      // Generic animate-in
      animateGenericIn();
      
      // Setup interactive effects
      setupCardHoverEffects();
      setupButtonEffects();
      setupModalAnimations();
      
      // Scroll animations
      setupScrollAnimations();
    });
  }

  // Exponer funciones globalmente para uso manual
  window.GSAPPremium = {
    animateSummaryCards,
    animateCounters,
    animateTableRows,
    animateMobileCards,
    animatePageHeader,
    animateFilterSection,
    animateGenericIn,
    successFeedback: window.gsapSuccessFeedback,
    pageTransitionIn
  };

  // Iniciar
  init();

  console.log('[GSAP Premium] 🚀 Animaciones premium inicializadas');

})();
