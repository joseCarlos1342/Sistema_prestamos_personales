// validacion.js

/**
 * Script de validación de formularios para la aplicación de préstamos
 * Implementa validaciones del lado del cliente para los formularios de
 * registro y edición de préstamos y abonos.
 */

document.addEventListener("DOMContentLoaded", function() {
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
            alert(`⚠️ El ${nombreCampo} debe ser mayor o igual a ${min}.`);
            input.classList.add("input-error");
            input.focus();
            return false;
        }
        
        // Validar que tenga máximo dos decimales
        if (!/^\d+(\.\d{1,2})?$/.test(input.value.replace(',', '.'))) {
            alert(`⚠️ El ${nombreCampo} solo puede tener hasta dos decimales.`);
            input.classList.add("input-error");
            input.focus();
            return false;
        }
        
        return true;
    }

    // Aplicar validaciones a todos los formularios
    document.querySelectorAll("form").forEach(form => {
        form.addEventListener("submit", function(e) {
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
            
            // Validar cuotas (entero positivo o vacío)
            if (cuotasInput && cuotasInput.value && parseInt(cuotasInput.value) < 0) {
                alert("⚠️ El número de cuotas no puede ser negativo.");
                cuotasInput.classList.add("input-error");
                cuotasInput.focus();
                e.preventDefault();
                return;
            }
            
            // Validar formato y coherencia de fecha
            if (fechaInput && fechaInput.value) {
                // Validar formato YYYY-MM-DD
                if (!/^\d{4}-\d{2}-\d{2}$/.test(fechaInput.value)) {
                    alert("⚠️ La fecha debe tener formato válido (YYYY-MM-DD).");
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
                    alert("⚠️ La fecha ingresada no es válida.");
                    fechaInput.classList.add("input-error");
                    fechaInput.focus();
                    e.preventDefault();
                }
            }
        });
    });
});