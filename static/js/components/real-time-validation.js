/**
 * Sistema de Validación en Tiempo Real
 * Validación instantánea mientras el usuario escribe
 */

class RealTimeValidator {
    constructor() {
        this.validators = new Map();
        this.debounceTimers = new Map();
        this.init();
    }

    init() {
        this.setupDefaultValidators();
        this.attachEventListeners();
    }

    setupDefaultValidators() {
        // Validadores para campos comunes del sistema de préstamos

        // Validación de montos
        this.addValidator('monto', {
            rules: [
                {
                    test: (value) => value !== '' && !isNaN(value) && parseFloat(value) > 0,
                    message: 'El monto debe ser un número mayor a 0'
                },
                {
                    test: (value) => parseFloat(value) <= 10000000, // 10 millones max
                    message: 'El monto no puede exceder $10,000,000'
                },
                {
                    test: (value) => parseFloat(value) >= 1000, // Mínimo 1000
                    message: 'El monto mínimo es $1,000'
                }
            ],
            transform: (value) => {
                // Formatear como moneda mientras escribe
                if (value && !isNaN(value)) {
                    return new Intl.NumberFormat('es-CO', {
                        style: 'currency',
                        currency: 'COP',
                        minimumFractionDigits: 0
                    }).format(value);
                }
                return value;
            }
        });

        // Validación de tasas de interés
        this.addValidator('interes', {
            rules: [
                {
                    test: (value) => value !== '' && !isNaN(value) && parseFloat(value) >= 0,
                    message: 'La tasa debe ser un número mayor o igual a 0'
                },
                {
                    test: (value) => parseFloat(value) <= 100,
                    message: 'La tasa no puede exceder el 100%'
                }
            ],
            format: 'percentage'
        });

        // Validación de números de cuotas
        this.addValidator('cuotas', {
            rules: [
                {
                    test: (value) => value !== '' && !isNaN(value) && parseInt(value) > 0,
                    message: 'El número de cuotas debe ser mayor a 0'
                },
                {
                    test: (value) => parseInt(value) <= 240, // Máximo 20 años
                    message: 'Máximo 240 cuotas (20 años)'
                }
            ]
        });

        // Validación de cédulas colombianas
        this.addValidator('cedula', {
            rules: [
                {
                    test: (value) => /^[0-9]{6,12}$/.test(value),
                    message: 'La cédula debe contener entre 6 y 12 dígitos'
                },
                {
                    test: (value) => this.validateCedulaAlgorithm(value),
                    message: 'Número de cédula inválido'
                }
            ],
            format: 'number'
        });

        // Validación de nombres
        this.addValidator('nombre', {
            rules: [
                {
                    test: (value) => value.length >= 2,
                    message: 'El nombre debe tener al menos 2 caracteres'
                },
                {
                    test: (value) => /^[a-záéíóúñü\s]+$/i.test(value),
                    message: 'Solo se permiten letras y espacios'
                }
            ],
            transform: (value) => {
                // Capitalizar primera letra de cada palabra
                return value.toLowerCase().replace(/\b\w/g, l => l.toUpperCase());
            }
        });

        // Validación de teléfonos colombianos
        this.addValidator('telefono', {
            rules: [
                {
                    test: (value) => /^[3][0-9]{9}$|^[6][0-1][0-9]{7}$/.test(value.replace(/\s/g, '')),
                    message: 'Formato: 3001234567 (móvil) o 601234567 (fijo)'
                }
            ],
            transform: (value) => {
                // Formatear teléfono
                const clean = value.replace(/\D/g, '');
                if (clean.length === 10) {
                    return clean.replace(/(\d{3})(\d{3})(\d{4})/, '$1 $2 $3');
                }
                return clean;
            }
        });

        // Validación de emails
        this.addValidator('email', {
            rules: [
                {
                    test: (value) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value),
                    message: 'Formato de email inválido'
                }
            ],
            transform: (value) => value.toLowerCase()
        });
    }

    validateCedulaAlgorithm(cedula) {
        // Algoritmo básico de validación de cédula colombiana
        if (cedula.length < 6) return false;

        // Verificar que no todos los dígitos sean iguales
        if (new Set(cedula.split('')).size === 1) return false;

        return true; // Simplificado para el ejemplo
    }

    addValidator(fieldType, config) {
        this.validators.set(fieldType, config);
    }

    attachEventListeners() {
        document.addEventListener('input', (e) => {
            const field = e.target;
            if (field.dataset && field.dataset.validate) {
                this.validateField(field);
            }
        });

        document.addEventListener('blur', (e) => {
            const field = e.target;
            if (field.dataset && field.dataset.validate) {
                this.validateField(field, true); // Validación completa en blur
            }
        }, true); // Use capture for blur as well just in case

        document.addEventListener('focus', (e) => {
            const field = e.target;
            if (field.dataset && field.dataset.validate) {
                this.clearFieldError(field);
            }
        }, true); // Use capture to detect focus events
    }

    validateField(field, immediate = false) {
        const validatorType = field.dataset.validate;
        const validator = this.validators.get(validatorType);

        if (!validator) return;

        const fieldId = field.id || field.name;

        // Debounce para validación suave (excepto en blur)
        if (!immediate) {
            clearTimeout(this.debounceTimers.get(fieldId));
            this.debounceTimers.set(fieldId, setTimeout(() => {
                this._performValidation(field, validator);
            }, 300));
        } else {
            this._performValidation(field, validator);
        }
    }

    _performValidation(field, validator) {
        const value = field.value.trim();
        let isValid = true;
        let errorMessage = '';

        // Ejecutar todas las reglas
        for (const rule of validator.rules) {
            if (!rule.test(value)) {
                isValid = false;
                errorMessage = rule.message;
                break; // Solo mostrar el primer error
            }
        }

        // Aplicar transformación si es válido
        if (isValid && validator.transform) {
            const transformed = validator.transform(value);
            if (transformed !== value) {
                field.value = transformed;
            }
        }

        // Aplicar formato
        if (isValid && validator.format) {
            this.applyFormat(field, validator.format);
        }

        // Mostrar/ocultar error
        if (isValid) {
            this.showFieldSuccess(field);
        } else {
            this.showFieldError(field, errorMessage);
        }

        // Disparar evento personalizado
        field.dispatchEvent(new CustomEvent('validation', {
            detail: { isValid, errorMessage, value }
        }));
    }

    applyFormat(field, format) {
        switch (format) {
            case 'percentage':
                if (field.value && !field.value.includes('%')) {
                    field.value += '%';
                }
                break;
            case 'number':
                field.value = field.value.replace(/\D/g, '');
                break;
        }
    }

    showFieldError(field, message) {
        field.classList.add('is-invalid');
        field.classList.remove('is-valid');

        let errorDiv = field.parentNode.querySelector('.invalid-feedback');
        if (!errorDiv) {
            errorDiv = document.createElement('div');
            errorDiv.className = 'invalid-feedback';
            field.parentNode.appendChild(errorDiv);
        }
        errorDiv.textContent = message;
        errorDiv.style.display = 'block';

        // Añadir animación de shake
        field.classList.add('shake');
        setTimeout(() => field.classList.remove('shake'), 500);
    }

    showFieldSuccess(field) {
        field.classList.add('is-valid');
        field.classList.remove('is-invalid');

        const errorDiv = field.parentNode.querySelector('.invalid-feedback');
        if (errorDiv) {
            errorDiv.style.display = 'none';
        }
    }

    clearFieldError(field) {
        field.classList.remove('is-invalid', 'is-valid');
        const errorDiv = field.parentNode.querySelector('.invalid-feedback');
        if (errorDiv) {
            errorDiv.style.display = 'none';
        }
    }

    // Validación de formulario completo
    validateForm(form) {
        const fields = form.querySelectorAll('[data-validate]');
        let isFormValid = true;

        fields.forEach(field => {
            this.validateField(field, true);
            if (field.classList.contains('is-invalid')) {
                isFormValid = false;
            }
        });

        return isFormValid;
    }

    // Validación en tiempo real para calculadora de préstamos
    setupLoanCalculator() {
        const montoField = document.querySelector('[data-validate="monto"]');
        const interesField = document.querySelector('[data-validate="interes"]');
        const cuotasField = document.querySelector('[data-validate="cuotas"]');

        if (montoField && interesField && cuotasField) {
            const calculateLoan = () => {
                const monto = parseFloat(montoField.value.replace(/[^\d]/g, ''));
                const interes = parseFloat(interesField.value) / 100;
                const cuotas = parseInt(cuotasField.value);

                if (monto && interes >= 0 && cuotas) {
                    const cuotaFija = this.calculateMonthlyPayment(monto, interes, cuotas);
                    const totalPagar = cuotaFija * cuotas;
                    const totalInteres = totalPagar - monto;

                    this.updateCalculationPreview({
                        cuotaFija,
                        totalPagar,
                        totalInteres
                    });
                }
            };

            [montoField, interesField, cuotasField].forEach(field => {
                field.addEventListener('input', () => {
                    setTimeout(calculateLoan, 500); // Debounce
                });
            });
        }
    }

    calculateMonthlyPayment(principal, monthlyRate, numPayments) {
        if (monthlyRate === 0) return principal / numPayments;

        return (principal * monthlyRate * Math.pow(1 + monthlyRate, numPayments)) /
            (Math.pow(1 + monthlyRate, numPayments) - 1);
    }

    updateCalculationPreview(calculation) {
        const previewDiv = document.getElementById('loan-preview');
        if (previewDiv) {
            previewDiv.innerHTML = `
                <div class="calculation-preview">
                    <h6>Vista Previa del Préstamo</h6>
                    <div class="row">
                        <div class="col-4">
                            <small>Cuota Fija:</small>
                            <div class="h6 text-primary">${this.formatCurrency(calculation.cuotaFija)}</div>
                        </div>
                        <div class="col-4">
                            <small>Total a Pagar:</small>
                            <div class="h6 text-info">${this.formatCurrency(calculation.totalPagar)}</div>
                        </div>
                        <div class="col-4">
                            <small>Total Interés:</small>
                            <div class="h6 text-warning">${this.formatCurrency(calculation.totalInteres)}</div>
                        </div>
                    </div>
                </div>
            `;
            previewDiv.classList.add('fade-in');
        }
    }

    formatCurrency(amount) {
        return new Intl.NumberFormat('es-CO', {
            style: 'currency',
            currency: 'COP',
            minimumFractionDigits: 0
        }).format(amount);
    }
}

// Inicializar validador
const realTimeValidator = new RealTimeValidator();

// API global
window.Validator = {
    validateForm: (form) => realTimeValidator.validateForm(form),
    addValidator: (type, config) => realTimeValidator.addValidator(type, config),
    setupLoanCalculator: () => realTimeValidator.setupLoanCalculator()
};

// Auto-setup cuando el DOM está listo
document.addEventListener('DOMContentLoaded', () => {
    // Setup automático para calculadora de préstamos
    if (document.querySelector('.loan-calculator, .simulador')) {
        realTimeValidator.setupLoanCalculator();
    }
});

// CSS adicional para animaciones de validación
const validationStyles = `
<style>
.shake {
    animation: shake 0.5s ease-in-out;
}

@keyframes shake {
    0%, 100% { transform: translateX(0); }
    25% { transform: translateX(-5px); }
    75% { transform: translateX(5px); }
}

.is-valid {
    border-color: var(--color-exito) !important;
    box-shadow: 0 0 0 0.2rem rgba(40, 167, 69, 0.25) !important;
}

.is-invalid {
    border-color: var(--color-error) !important;
    box-shadow: 0 0 0 0.2rem rgba(220, 53, 69, 0.25) !important;
}

.invalid-feedback {
    color: var(--color-error);
    font-size: 0.875rem;
    margin-top: 0.25rem;
    animation: slideDown 0.3s ease;
}

@keyframes slideDown {
    from {
        opacity: 0;
        transform: translateY(-10px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

.calculation-preview {
    background: var(--color-gris-muy-claro);
    border-radius: var(--radio-md);
    padding: 1rem;
    margin-top: 1rem;
    border-left: 4px solid var(--color-primario);
}
</style>
`;

document.head.insertAdjacentHTML('beforeend', validationStyles);