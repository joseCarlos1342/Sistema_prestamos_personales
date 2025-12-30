// ===== SISTEMA DE LOGIN PROFESIONAL =====
document.addEventListener('DOMContentLoaded', function () {
    // Configurar token CSRF
    const csrfToken = document.querySelector('meta[name="csrf-token"]');
    const csrfInput = document.getElementById('csrf_token');
    if (csrfToken && csrfInput) {
        csrfInput.value = csrfToken.getAttribute('content');
    }

    const loginForm = document.getElementById('loginForm');
    const submitBtn = document.getElementById('loginButton');
    const container = document.querySelector('.login-container-card');
    const usernameField = document.getElementById('username');
    const passwordField = document.getElementById('password');
    const togglePasswordBtn = document.getElementById('togglePassword');
    const rememberCheckbox = document.getElementById('remember');

    let isPasswordVisible = false;

    // ===== TOGGLE DE CONTRASEÑA =====
    if (togglePasswordBtn && passwordField) {
        togglePasswordBtn.addEventListener('click', function (e) {
            e.preventDefault();

            isPasswordVisible = !isPasswordVisible;

            if (isPasswordVisible) {
                passwordField.type = 'text';
                togglePasswordBtn.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"></path><line x1="1" y1="1" x2="23" y2="23"></line></svg>';
                togglePasswordBtn.setAttribute('aria-label', 'Ocultar contraseña');
            } else {
                passwordField.type = 'password';
                togglePasswordBtn.innerHTML = '<svg class="eye-icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>';
                togglePasswordBtn.setAttribute('aria-label', 'Mostrar contraseña');
            }

            // Mantener focus en el campo de contraseña
            passwordField.focus();
        });
    }

    // ===== VALIDACIÓN EN TIEMPO REAL =====
    function validateField(field, errorElementId) {
        const errorElement = document.getElementById(errorElementId);
        const formGroup = field.closest('.form-group');

        if (!field.value.trim()) {
            errorElement.textContent = `El campo ${field.labels[0].textContent.toLowerCase()} es requerido`;
            formGroup.classList.add('has-error');
            return false;
        } else {
            errorElement.textContent = '';
            formGroup.classList.remove('has-error');
            return true;
        }
    }

    // Validación en tiempo real - más simple
    if (usernameField) {
        usernameField.addEventListener('input', () => {
            if (usernameField.value.trim()) {
                clearFieldError(usernameField, 'username-error');
            }
        });
    }

    if (passwordField) {
        passwordField.addEventListener('input', () => {
            if (passwordField.value.trim()) {
                clearFieldError(passwordField, 'password-error');
            }
        });
    }

    // ===== MANEJO DEL FORMULARIO =====
    if (loginForm && submitBtn) {
        loginForm.addEventListener('submit', function (e) {
            e.preventDefault();

            // Validación simple y directa
            let isValid = true;

            // Validar username
            if (!usernameField.value.trim()) {
                showFieldError(usernameField, 'username-error', 'El campo usuario es requerido');
                isValid = false;
            } else {
                clearFieldError(usernameField, 'username-error');
            }

            // Validar password
            if (!passwordField.value.trim()) {
                showFieldError(passwordField, 'password-error', 'El campo contraseña es requerido');
                isValid = false;
            } else {
                clearFieldError(passwordField, 'password-error');
            }

            if (!isValid) {
                // Enfocar primer campo con error
                const firstErrorField = document.querySelector('.form-group.has-error input');
                if (firstErrorField) {
                    firstErrorField.focus();
                }
                return;
            }

            // Mostrar estado de carga
            submitBtn.disabled = true;
            submitBtn.classList.add('loading');
            container.classList.add('loading');

            // Limpiar errores previos
            clearServerErrors();

            // Enviar formulario inmediatamente (sin deshabilitar campos antes)
            setTimeout(() => {
                loginForm.submit();
                // Deshabilitar campos después del envío
                usernameField.disabled = true;
                passwordField.disabled = true;
                if (rememberCheckbox) rememberCheckbox.disabled = true;
            }, 50);
        });
    }

    // ===== FUNCIONES DE UTILIDAD =====
    function showFieldError(field, errorId, message) {
        const errorElement = document.getElementById(errorId);
        const formGroup = field.closest('.form-group');

        if (errorElement && formGroup) {
            errorElement.textContent = message;
            formGroup.classList.add('has-error');
            formGroup.classList.remove('has-success');
        }
    }

    function clearFieldError(field, errorId) {
        const errorElement = document.getElementById(errorId);
        const formGroup = field.closest('.form-group');

        if (errorElement && formGroup) {
            errorElement.textContent = '';
            formGroup.classList.remove('has-error');
        }
    }

    function clearServerErrors() {
        const existingAlerts = document.querySelectorAll('.alerta-base');
        existingAlerts.forEach(alert => alert.remove());
    }

    function restoreFormState() {
        if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.classList.remove('loading');
        }

        if (container) {
            container.classList.remove('loading');
        }

        // Rehabilitar campos
        if (usernameField) usernameField.disabled = false;
        if (passwordField) passwordField.disabled = false;
        if (rememberCheckbox) rememberCheckbox.disabled = false;
    }

    // ===== SOPORTE PARA TECLADO =====

    // Enter en cualquier campo envía el formulario
    [usernameField, passwordField].forEach(field => {
        if (field) {
            field.addEventListener('keydown', function (e) {
                if (e.key === 'Enter' && !submitBtn.disabled) {
                    e.preventDefault();
                    submitBtn.click();
                }
            });
        }
    });

    // Espacio en checkbox toggle
    if (rememberCheckbox) {
        rememberCheckbox.addEventListener('keydown', function (e) {
            if (e.key === ' ') {
                e.preventDefault();
                this.checked = !this.checked;
            }
        });
    }

    // ===== RESTAURAR ESTADO EN CASO DE ERROR DEL SERVIDOR =====
    // Si la página se recarga con errores, restaurar estado normal
    window.addEventListener('pageshow', function (e) {
        if (e.persisted) {
            restoreFormState();
        }
    });

    // Restaurar estado inicial si hay errores del servidor
    setTimeout(() => {
        restoreFormState();
    }, 100);

    // ===== RECORDARME - PERSISTENCIA =====
    if (rememberCheckbox && usernameField) {
        // Cargar usuario guardado
        const savedUsername = localStorage.getItem('rememberedUsername');
        if (savedUsername) {
            usernameField.value = savedUsername;
            rememberCheckbox.checked = true;
        }

        // Guardar/eliminar usuario según checkbox
        rememberCheckbox.addEventListener('change', function () {
            if (this.checked && usernameField.value.trim()) {
                localStorage.setItem('rememberedUsername', usernameField.value.trim());
            } else {
                localStorage.removeItem('rememberedUsername');
            }
        });

        // Actualizar localStorage cuando cambie el usuario
        usernameField.addEventListener('input', function () {
            if (rememberCheckbox.checked) {
                if (this.value.trim()) {
                    localStorage.setItem('rememberedUsername', this.value.trim());
                } else {
                    localStorage.removeItem('rememberedUsername');
                }
            }
        });
    }

    // ===== ACCESIBILIDAD iOS - PREVENIR ZOOM =====
    if (/iPad|iPhone|iPod/.test(navigator.userAgent)) {
        const inputs = document.querySelectorAll('input');
        inputs.forEach(input => {
            const computedFontSize = window.getComputedStyle(input).fontSize;
            if (parseFloat(computedFontSize) < 16) {
                input.style.fontSize = '16px';
            }
        });
    }

    // ===== ANALYTICS Y DEBUG =====
    // ===== RESPONSIVE BEHAVIOR JAVASCRIPT =====

    // Detectar cambios de orientación y redimensionamiento
    let resizeTimeout;
    function handleResize() {
        clearTimeout(resizeTimeout);
        resizeTimeout = setTimeout(() => {
            // Ajustar altura del viewport en móviles
            const vh = window.innerHeight * 0.01;
            document.documentElement.style.setProperty('--vh', `${vh}px`);

            // Viewport height ajustado para móviles
        }, 100);
    }

    window.addEventListener('resize', handleResize);
    window.addEventListener('orientationchange', handleResize);

    // Ejecutar al cargar
    handleResize();

    // ===== OPTIMIZACIÓN DE PERFORMANCE MÓVIL =====

    // Detectar si es un dispositivo touch
    if ('ontouchstart' in window) {
        document.body.classList.add('touch-device');

        // Optimizar eventos touch
        const inputs = document.querySelectorAll('input');
        inputs.forEach(input => {
            input.addEventListener('touchstart', function () {
                this.focus();
            }, { passive: true });
        });
    }

    // Detectar capacidades del dispositivo
    const deviceCapabilities = {
        touch: 'ontouchstart' in window,
        hover: window.matchMedia('(hover: hover)').matches,
        pointer: window.matchMedia('(pointer: fine)').matches,
        reduceMotion: window.matchMedia('(prefers-reduced-motion: reduce)').matches,
        darkMode: window.matchMedia('(prefers-color-scheme: dark)').matches,
        highContrast: window.matchMedia('(prefers-contrast: high)').matches
    };

    // Sistema de login inicializado correctamente
});

// ===== CSS CUSTOM PROPERTIES DINÁMICAS =====
// Actualizar viewport height para móviles
function updateViewportHeight() {
    const vh = window.innerHeight * 0.01;
    document.documentElement.style.setProperty('--vh', `${vh}px`);
}

// Configurar viewport height inicial y en cambios
updateViewportHeight();
window.addEventListener('resize', updateViewportHeight);
window.addEventListener('orientationchange', () => {
    setTimeout(updateViewportHeight, 100);
});

// ===== PROGRESSIVE ENHANCEMENT =====
// Mejorar experiencia si el browser soporta features avanzadas
if ('IntersectionObserver' in window) {
    // IntersectionObserver disponible para optimizaciones
}

if ('ResizeObserver' in window) {
    // Observer para cambios de tamaño del container
    const resizeObserver = new ResizeObserver(entries => {
        for (let entry of entries) {
            const { width } = entry.contentRect;
            // Aplicar clases basadas en el ancho del contenedor
            if (width < 300) {
                entry.target.classList.add('very-narrow');
            } else {
                entry.target.classList.remove('very-narrow');
            }
        }
    });

    const loginContainer = document.querySelector('.login-container-card');
    if (loginContainer) {
        resizeObserver.observe(loginContainer);
    }
}

// ===== ACCESSIBILITY ENHANCEMENTS =====
// Mejorar navegación por teclado
document.addEventListener('keydown', (e) => {
    // Esc para cerrar mensajes de error
    if (e.key === 'Escape') {
        const errors = document.querySelectorAll('.form-group.has-error');
        errors.forEach(group => group.classList.remove('has-error'));
    }

    // Alt + L para enfocar campo de login
    if (e.altKey && e.key.toLowerCase() === 'l') {
        e.preventDefault();
        const usernameField = document.getElementById('username');
        if (usernameField) {
            usernameField.focus();
            usernameField.select();
        }
    }
});

// Sistema responsive y accesible cargado
