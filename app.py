from flask import Flask
import os

from gui.routes import gui_blueprint


def create_app():

    app = Flask(__name__)

    public_mode = os.environ.get("FPGA_PUBLIC_MODE", "false").lower() in {"1", "true", "yes"}
    try:
        max_content_length = int(os.environ.get("FPGA_MAX_CONTENT_LENGTH", "1048576" if public_mode else str(50 * 1024 * 1024)))
    except ValueError:
        max_content_length = 1024 * 1024 if public_mode else 50 * 1024 * 1024
    app.config.update(MAX_CONTENT_LENGTH=max_content_length, FPGA_PUBLIC_MODE=public_mode, DEBUG=False)

    app.register_blueprint(gui_blueprint)

    return app


app = create_app()


if __name__ == "__main__":

    print("\n" + "=" * 60)

    print("INTELLIGENT FPGA DESIGN ANALYSIS")
    print("AND OPTIMIZATION PLATFORM")

    print("=" * 60)

    print("\nApplication address:")
    print("http://127.0.0.1:5000")

    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
        use_reloader=False,
        threaded=True
    )
