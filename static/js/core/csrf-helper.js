/**
 * CSRF Helper - Provides CSRF token for AJAX requests
 * Simple utility to access CSRF token from meta tag
 */

(function() {
    'use strict';

    // Get CSRF token from meta tag
    function getCSRFToken() {
        const metaTag = document.querySelector('meta[name="csrf-token"]');
        return metaTag ? metaTag.getAttribute('content') : null;
    }

    // Expose globally for easy access
    window.csrfToken = getCSRFToken();

    // Helper function for fetch requests
    window.getCSRFHeaders = function() {
        const token = getCSRFToken();
        return token ? {
            'X-CSRFToken': token,
            'Content-Type': 'application/json'
        } : {
            'Content-Type': 'application/json'
        };
    };

    // Helper for form data
    window.addCSRFToForm = function(formData) {
        const token = getCSRFToken();
        if (token) {
            formData.append('csrf_token', token);
        }
        return formData;
    };

    // Auto-setup for jQuery AJAX if available
    if (typeof $ !== 'undefined') {
        $.ajaxSetup({
            beforeSend: function(xhr, settings) {
                const token = getCSRFToken();
                if (token && !/^(GET|HEAD|OPTIONS|TRACE)$/i.test(settings.type) && !this.crossDomain) {
                    xhr.setRequestHeader("X-CSRFToken", token);
                }
            }
        });
    }

    console.log('✅ CSRF Helper loaded successfully');

})();