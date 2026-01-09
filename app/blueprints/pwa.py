# -*- coding: utf-8 -*-
"""
PWA Blueprint - Progressive Web App Support
===========================================
Servicio de manifest, service worker y recursos offline.
"""

from flask import Blueprint, send_file, jsonify, current_app
import os

bp = Blueprint("pwa", __name__)


@bp.route("/manifest.json")
def serve_manifest():
    try:
        manifest_path = os.path.join(current_app.static_folder, "manifest.json")
        return send_file(manifest_path, mimetype="application/json")
    except Exception as e:
        print(f"Error sirviendo manifest: {e}")
        return jsonify({"error": "Manifest no disponible"}), 404


@bp.route("/sw.js")
def serve_service_worker():
    try:
        sw_path = os.path.join(current_app.static_folder, "sw.js")
        return send_file(sw_path, mimetype="application/javascript")
    except Exception as e:
        print(f"Error sirviendo SW: {e}")
        return (
            "console.error('Service Worker no disponible');",
            404,
            {"Content-Type": "application/javascript"},
        )


@bp.route("/offline")
def offline():
    from flask import render_template

    return render_template("offline.html")
