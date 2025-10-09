from os import environ, getenv
from flask import Flask

from __init__ import create_app

app: Flask = create_app()

env: str = getenv("ENV", "dev")
debug = True
if env == "prod":
    debug = False

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(environ.get('PORT', 8080)), threaded=True, debug=debug, use_reloader=False)
