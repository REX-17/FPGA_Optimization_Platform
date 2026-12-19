from flask import Flask

from gui.routes import gui_blueprint


def create_app():

    app = Flask(__name__)

    app.config.update(
        MAX_CONTENT_LENGTH=50 * 1024 * 1024,
        DEBUG=False
    )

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
        host="127.0.0.1",
        port=5000,
        debug=False,
        use_reloader=False,
        threaded=True
    )