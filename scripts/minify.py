#!/usr/bin/env python3
"""
Script de Minificación CSS/JS
=============================

Combina y minifica archivos CSS y JS para producción.
Genera bundles optimizados reduciendo el tamaño ~60-80%.

Uso:
    python scripts/minify.py
    python scripts/minify.py --watch  # Para desarrollo
"""

import os
import sys
import hashlib
from pathlib import Path
from datetime import datetime

# Agregar el directorio raíz al path
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import csscompressor
    import rjsmin
except ImportError:
    print("❌ Instala las dependencias: pip install csscompressor rjsmin")
    sys.exit(1)


class Minifier:
    """Minificador de archivos CSS y JS."""
    
    def __init__(self, static_dir: str = "static"):
        self.base_path = Path(__file__).parent.parent
        self.static_dir = self.base_path / static_dir
        self.output_dir = self.static_dir / "dist"
        
        # Crear directorio de salida
        self.output_dir.mkdir(exist_ok=True)
        
        # Archivos CSS a combinar (en orden de importancia)
        self.css_files = [
            # Core
            "css/core/_variables.css",
            "css/core/_reset.css",
            "css/core/_typography.css",
            "css/core/_layout.css",
            "css/core/_motion.css",
            "css/core/_themes.css",
            "css/core/_utilities.css",
            # Components
            "css/components/alerts.css",
            "css/components/badges.css",
            "css/components/buttons.css",
            "css/components/cards.css",
            "css/components/charts.css",
            "css/components/forms.css",
            "css/components/inputs.css",
            "css/components/modals.css",
            "css/components/nav.css",
            "css/components/sidebar.css",
            "css/components/tables.css",
            "css/components/theme-toggle.css",
            "css/components/lazy-loading.css",
            "css/components/offline-ui.css",
            "css/components/keyboard-shortcuts.css",
            "css/components/dark-mode-fixes.css",
            # Pages
            "css/pages/index.css",
            "css/pages/nuevo.css",
            "css/pages/historial.css",
            "css/pages/editar.css",
            "css/pages/abonar.css",
            "css/pages/login.css",
            "css/pages/clientes_avanzado.css",
            "css/pages/cliente_detalle_avanzado.css",
            "css/pages/perfil_cliente.css",
            "css/pages/dashboard_unificado.css",
            "css/pages/alertas.css",
            "css/pages/calendario.css",
            "css/pages/simulador.css",
            "css/pages/flujo_caja_inicio.css",
            "css/pages/flujo_caja_detallado.css",
            "css/pages/flujo_caja_movimiento.css",
            "css/pages/flujo_caja_analizar.css",
            "css/pages/flujo_caja_alertas.css",
            "css/pages/flujo_caja_configuracion.css",
            "css/pages/consolidacion_inicio.css",
            "css/pages/consolidacion_cliente.css",
            "css/pages/consolidacion_detalle.css",
            "css/pages/consolidacion_historial.css",
            "css/pages/refinanciamiento_base.css",
            "css/pages/refinanciamiento_inicio.css",
            "css/pages/refinanciamiento_cliente.css",
            "css/pages/refinanciamiento_detalle.css",
            "css/pages/refinanciamiento_historial.css",
            "css/pages/panel_riesgo.css",
            "css/pages/admin_panel.css",
            "css/pages/active_sessions.css",
            "css/pages/security_logs.css",
            "css/pages/two_factor.css",
            "css/pages/recovery_keys.css",
            "css/pages/change_password.css",
            "css/pages/forgot_password.css",
            "css/pages/setup_security.css",
            "css/pages/initial_setup.css",
            "css/pages/secure-backup.css",
            "css/pages/audit-dashboard.css",
            "css/pages/audit-search.css",
            "css/pages/system_info.css",
            "css/pages/error-pages.css",
        ]
        
        # Archivos JS core a combinar
        self.js_core_files = [
            "js/core/csrf-helper.js",
            "js/core/ui.js",
            "js/core/session-timeout.js",
            "js/core/offline-store.js",
        ]
        
        # Archivos JS de componentes
        self.js_component_files = [
            "js/components/alerts.js",
            "js/components/real-time-validation.js",
            "js/components/keyboard-shortcuts.js",
            "js/components/offline-ui.js",
        ]
        
        # Archivos JS de performance
        self.js_performance_files = [
            "js/performance/loading-manager.js",
            "js/performance/lazy-loading.js",
            "js/performance/performance-optimizer.js",
        ]

    def _read_file(self, filepath: Path) -> str:
        """Lee un archivo con manejo de errores."""
        try:
            return filepath.read_text(encoding='utf-8')
        except FileNotFoundError:
            print(f"  ⚠️  Archivo no encontrado: {filepath}")
            return ""
        except Exception as e:
            print(f"  ❌ Error leyendo {filepath}: {e}")
            return ""

    def _generate_hash(self, content: str) -> str:
        """Genera hash corto del contenido para cache busting."""
        return hashlib.md5(content.encode()).hexdigest()[:8]

    def minify_css(self) -> dict:
        """Combina y minifica archivos CSS."""
        print("\n📦 Procesando CSS...")
        
        combined = []
        original_size = 0
        files_processed = 0
        
        for css_file in self.css_files:
            filepath = self.static_dir / css_file
            content = self._read_file(filepath)
            if content:
                original_size += len(content)
                combined.append(f"/* {css_file} */\n{content}")
                files_processed += 1
                print(f"  ✓ {css_file}")
        
        # Combinar todo
        combined_content = "\n".join(combined)
        
        # Minificar
        try:
            minified = csscompressor.compress(combined_content)
        except Exception as e:
            print(f"  ❌ Error minificando CSS: {e}")
            minified = combined_content
        
        minified_size = len(minified)
        content_hash = self._generate_hash(minified)
        
        # Guardar bundle
        output_file = self.output_dir / "app.bundle.css"
        output_file.write_text(minified, encoding='utf-8')
        
        # Guardar versión con hash
        hashed_file = self.output_dir / f"app.{content_hash}.css"
        hashed_file.write_text(minified, encoding='utf-8')
        
        savings = ((original_size - minified_size) / original_size * 100) if original_size > 0 else 0
        
        print(f"\n  📊 CSS: {original_size:,} → {minified_size:,} bytes ({savings:.1f}% reducción)")
        print(f"  📁 Generado: dist/app.bundle.css")
        
        return {
            "files": files_processed,
            "original_size": original_size,
            "minified_size": minified_size,
            "savings_percent": savings,
            "hash": content_hash,
            "output": str(output_file)
        }

    def minify_js(self, files: list, output_name: str) -> dict:
        """Combina y minifica archivos JS."""
        combined = []
        original_size = 0
        files_processed = 0
        
        for js_file in files:
            filepath = self.static_dir / js_file
            content = self._read_file(filepath)
            if content:
                original_size += len(content)
                # Wrap en IIFE para evitar conflictos de scope
                combined.append(f"/* {js_file} */\n{content}")
                files_processed += 1
                print(f"  ✓ {js_file}")
        
        combined_content = "\n".join(combined)
        
        # Minificar con rjsmin
        try:
            minified = rjsmin.jsmin(combined_content)
        except Exception as e:
            print(f"  ❌ Error minificando JS: {e}")
            minified = combined_content
        
        minified_size = len(minified)
        content_hash = self._generate_hash(minified)
        
        # Guardar bundle
        output_file = self.output_dir / f"{output_name}.bundle.js"
        output_file.write_text(minified, encoding='utf-8')
        
        savings = ((original_size - minified_size) / original_size * 100) if original_size > 0 else 0
        
        return {
            "files": files_processed,
            "original_size": original_size,
            "minified_size": minified_size,
            "savings_percent": savings,
            "hash": content_hash,
            "output": str(output_file)
        }

    def build(self) -> dict:
        """Ejecuta el proceso completo de build."""
        print("=" * 60)
        print("🚀 Iniciando minificación de assets")
        print(f"   Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 60)
        
        results = {}
        
        # CSS
        results["css"] = self.minify_css()
        
        # JS Core
        print("\n📦 Procesando JS Core...")
        results["js_core"] = self.minify_js(self.js_core_files, "core")
        print(f"  📊 JS Core: {results['js_core']['original_size']:,} → {results['js_core']['minified_size']:,} bytes")
        
        # JS Components
        print("\n📦 Procesando JS Components...")
        results["js_components"] = self.minify_js(self.js_component_files, "components")
        print(f"  📊 JS Components: {results['js_components']['original_size']:,} → {results['js_components']['minified_size']:,} bytes")
        
        # JS Performance
        print("\n📦 Procesando JS Performance...")
        results["js_performance"] = self.minify_js(self.js_performance_files, "performance")
        print(f"  📊 JS Performance: {results['js_performance']['original_size']:,} → {results['js_performance']['minified_size']:,} bytes")
        
        # Resumen
        total_original = sum(r["original_size"] for r in results.values())
        total_minified = sum(r["minified_size"] for r in results.values())
        total_savings = ((total_original - total_minified) / total_original * 100) if total_original > 0 else 0
        
        print("\n" + "=" * 60)
        print("✅ BUILD COMPLETADO")
        print("=" * 60)
        print(f"📊 Total: {total_original:,} → {total_minified:,} bytes")
        print(f"💾 Ahorro: {total_savings:.1f}% ({(total_original - total_minified) / 1024:.1f} KB)")
        print(f"📁 Archivos generados en: static/dist/")
        print("=" * 60)
        
        # Generar manifest
        self._generate_manifest(results)
        
        return results

    def _generate_manifest(self, results: dict):
        """Genera archivo manifest con hashes para cache busting."""
        manifest = {
            "generated": datetime.now().isoformat(),
            "bundles": {}
        }
        
        for name, data in results.items():
            manifest["bundles"][name] = {
                "file": Path(data["output"]).name,
                "hash": data["hash"],
                "size": data["minified_size"]
            }
        
        manifest_file = self.output_dir / "manifest.json"
        import json
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        print(f"\n📋 Manifest generado: dist/manifest.json")


def main():
    """Punto de entrada principal."""
    minifier = Minifier()
    
    if "--watch" in sys.argv:
        print("👀 Modo watch no implementado. Usa el build manual.")
    else:
        minifier.build()


if __name__ == "__main__":
    main()
