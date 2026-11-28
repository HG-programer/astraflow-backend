"""Flask application entrypoint for AstraFlow AI Traffic Intelligence."""

from typing import Optional

from flask import Flask, jsonify
from flask_cors import CORS

from .api.routes import api_bp
from .database import Database
from .engine.stream_manager import StreamManager


def create_app(db_path: Optional[str] = None) -> Flask:
    """Create and configure the AstraFlow Flask app."""
    app = Flask(__name__)

    CORS(
        app,
        resources={
            r"/api/*": {
                "origins": ["http://localhost:4200", "http://127.0.0.1:4200", "http://localhost:4300", "*"],
                "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                "allow_headers": ["Content-Type", "Authorization"],
            }
        },
    )

    db = Database(db_path=db_path)
    app.config["ASTRAFLOW_DB"] = db
    app.config["ASTRAFLOW_STREAMS"] = StreamManager(db)

    app.register_blueprint(api_bp, url_prefix="/api")

    @app.route("/")
    def index():
        return jsonify({
            "message": "Welcome to AstraFlow AI Traffic Intelligence API",
            "docs": "/api/health",
            "frontend": "http://localhost:4200",
        })

    return app


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("AstraFlow AI Backend & Traffic Intelligence Engine")
    print("=" * 60)
    print(" * Server listening at: http://127.0.0.1:5000")
    print(" * API Health check:    http://127.0.0.1:5000/api/health")
    print(" * Live Video Stream:   http://127.0.0.1:5000/api/video_feed")
    print(" * Dashboard API:       http://127.0.0.1:5000/api/dashboard")
    print(" * Live Monitor API:    http://127.0.0.1:5000/api/live-monitor")
    print(" * Angular UI Expected: http://localhost:4200")
    print("=" * 60 + "\n")

    app = create_app()
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True, use_reloader=False)
