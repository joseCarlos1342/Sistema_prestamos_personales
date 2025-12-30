// validacion.js

/**
 * Script de validación de formularios para la aplicación de préstamos
 * Implementa validaciones del lado del cliente para los formularios de
 * registro y edición de préstamos y abonos.
 */

document.addEventListener("DOMContentLoaded", function () {

    // No ejecutar en la página del simulador
    if (window.SIMULATOR_PAGE) {
        return;
    }

    // ===== MEJORAS ESPECÍFICAS PARA NUEVO PRÉSTAMO =====
    initializeNuevoPrestamo();

    function initializeNuevoPrestamo() {
        const form = document.querySelector('.formulario-prestamo');
        if (!form) return;

        // Auto-llenar fecha actual
        const fechaInput = form.querySelector('#fecha');
        if (fechaInput && !fechaInput.value) {
            fechaInput.value = new Date().toISOString().split('T')[0];
        }

        // Formateo automático de números
        setupNumberFormatting();

        // Cálculos dinámicos
        setupDynamicCalculations();

        // Estado de envío visual
        setupSubmitState();
    }

    function setupNumberFormatting() {
        const montoInput = document.querySelector('#monto');
        const interesInput = document.querySelector('#interes');

        [montoInput, interesInput].forEach(input => {
            if (!input) return;

            input.addEventListener('input', function () {
                // Formatear números mientras se escribe
                let value = this.value.replace(/[^\d.]/g, '');
                const parts = value.split('.');
                if (parts.length > 2) {
                    value = parts[0] + '.' + parts[1];
                }
                if (parts[1] && parts[1].length > 2) {
                    value = parts[0] + '.' + parts[1].substring(0, 2);
                }
                this.value = value;
            });

            input.addEventListener('blur', function () {
                if (this.value && !isNaN(this.value)) {
                    this.value = parseFloat(this.value).toFixed(2);
                }
            });
        });
    }

    function setupDynamicCalculations() {
        const montoInput = document.querySelector('#monto');
        const interesInput = document.querySelector('#interes');
        // TODO: Implementar cálculos dinámicos con cuotas y frecuencia en el futuro

        if (!montoInput || !interesInput) return;

        // Mostrar cálculo estimado del interés mensual
        const showInterestCalculation = () => {
            const monto = parseFloat(montoInput.value) || 0;
            const interes = parseFloat(interesInput.value) || 0;
            const interesAmount = (monto * interes) / 100;

            if (monto > 0 && interes > 0) {
                showTempInfo(montoInput, `💰 Interés mensual estimado: $${interesAmount.toLocaleString('es-CO', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`);
            }
        };

        [montoInput, interesInput].forEach(input => {
            input.addEventListener('blur', showInterestCalculation);
        });
    }

    function setupSubmitState() {
        const form = document.querySelector('.formulario-prestamo');
        const submitBtn = form?.querySelector('.btn-registrar');

        if (!form || !submitBtn) return;

        form.addEventListener('submit', function () {
            this.classList.add('enviando');
            submitBtn.textContent = '💾 Registrando...';
            submitBtn.disabled = true;
        });
    }

    function showTempInfo(element, message) {
        // Remover mensaje anterior si existe
        const existingInfo = element.parentNode.querySelector('.info-temp');
        if (existingInfo) existingInfo.remove();

        // Crear nuevo mensaje usando clase CSS
        const info = document.createElement('div');
        info.className = 'info-temp';
        info.textContent = message;

        element.parentNode.appendChild(info);

        // Animación de entrada con requestAnimationFrame para mejor performance
        requestAnimationFrame(() => {
            info.classList.add('info-temp-visible');
        });

        // Auto-remover después de 4 segundos
        setTimeout(() => {
            if (info.parentNode) {
                info.classList.remove('info-temp-visible');
                setTimeout(() => info.remove(), 300);
            }
        }, 4000);
    }
    /**
     * Valida que un campo contenga un número decimal válido
     * @param {HTMLInputElement} input - El elemento input a validar
     * @param {number} min - Valor mínimo aceptable
     * @param {string} nombreCampo - Nombre del campo para mensajes de error
     * @returns {boolean} - True si es válido, false si no cumple las condiciones
     */
    function validarNumero(input, min, nombreCampo) {
        // Normaliza el formato con punto decimal
        const valor = parseFloat(input.value.replace(',', '.'));

        // Validar que sea un número válido y mayor al mínimo
        if (isNaN(valor) || valor < min) {
            // Usar sistema de alertas si está disponible, fallback a alert nativo
            if (typeof Alerts !== 'undefined' && Alerts.warning) {
                Alerts.warning(`El ${nombreCampo} debe ser mayor o igual a ${min}.`);
            }
            input.classList.add("input-error");
            input.focus();
            return false;
        }

        if (!/^\d+(\.\d{1,2})?$/.test(input.value.replace(',', '.'))) {
            if (typeof Alerts !== 'undefined' && Alerts.warning) {
                Alerts.warning(`El ${nombreCampo} solo puede tener hasta dos decimales.`);
            }
            input.classList.add("input-error");
            input.focus();
            return false;
        }

        return true;
    }

    // Aplicar validaciones solo a formularios de préstamos y abonos
    // Selector específico para evitar aplicar a formularios de búsqueda/filtros
    const loanFormSelectors = '.formulario-prestamo, .formulario-abono, form[data-validate="loan"], form[data-validate="payment"]';
    document.querySelectorAll(loanFormSelectors).forEach(form => {
        form.addEventListener("submit", function (e) {
            // Limpiar indicadores de error previos
            form.querySelectorAll(".input-error").forEach(el => el.classList.remove("input-error"));

            // Obtener referencias a los campos comunes
            const montoInput = form.querySelector("#monto");
            const interesInput = form.querySelector("#interes");
            const cuotasInput = form.querySelector("#cuotas");
            const fechaInput = form.querySelector("#fecha");

            // Validar campo de monto si existe
            if (montoInput && !validarNumero(montoInput, 0.01, "monto")) {
                e.preventDefault();
                return;
            }

            // Validar campo de interés si existe
            if (interesInput && !validarNumero(interesInput, 0, "interés")) {
                e.preventDefault();
                return;
            }

            if (cuotasInput && cuotasInput.value && parseInt(cuotasInput.value) < 0) {
                if (typeof Alerts !== 'undefined' && Alerts.warning) {
                    Alerts.warning("El número de cuotas no puede ser negativo.");
                }
                cuotasInput.classList.add("input-error");
                cuotasInput.focus();
                e.preventDefault();
                return;
            }

            // Validar formato y coherencia de fecha
            if (fechaInput && fechaInput.value) {
                if (!/^\d{4}-\d{2}-\d{2}$/.test(fechaInput.value)) {
                    if (typeof Alerts !== 'undefined' && Alerts.warning) {
                        Alerts.warning("La fecha debe tener formato válido (YYYY-MM-DD).");
                    }
                    fechaInput.classList.add("input-error");
                    fechaInput.focus();
                    e.preventDefault();
                    return;
                }

                // Validar que la fecha sea coherente (día válido para el mes)
                const [yyyy, mm, dd] = fechaInput.value.split('-').map(Number);
                const fechaObj = new Date(yyyy, mm - 1, dd);
                if (
                    fechaObj.getFullYear() !== yyyy ||
                    (fechaObj.getMonth() + 1) !== mm ||
                    fechaObj.getDate() !== dd
                ) {
                    if (typeof Alerts !== 'undefined' && Alerts.warning) {
                        Alerts.warning("La fecha ingresada no es válida.");
                    }
                    fechaInput.classList.add("input-error");
                    fechaInput.focus();
                    e.preventDefault();
                }
            }
        });
    });
});