# -*- coding: utf-8 -*-
"""
PWA Blueprint - Progressive Web App Support
===========================================
Servicio de manifest, service worker y recursos offline.
"""

from flask import Blueprint, send_file, jsonify
from app.services.audit_manager import LogManager

bp = Blueprint('pwa', __name__)

@bp.route('/manifest.json')
def serve_manifest():
    try:
        return send_file('static/manifest.json', mimetype='application/json')
    except Exception as e:
        return jsonify({"error": "Manifest no disponible"}), 404

@bp.route('/sw.js')
def serve_service_worker():
    try:
        return send_file('static/sw.js', mimetype='application/javascript')
    except Exception as e:
        return "console.error('Service Worker no disponible');", 404, {'Content-Type': 'application/javascript'}

@bp.route('/offline')
def offline():
    from flask import render_template
    return render_template('offline.html')
