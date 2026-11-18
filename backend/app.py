from flask import Flask
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from config.database import init_db
from config.config import Config
from routes.auth_routes import auth_bp
from routes.admin_routes import admin_bp
from routes.staff_routes import staff_bp
from routes.user_routes import user_bp
from services.auth_services import configure_jwt

def create_app():
    flask_app = Flask(__name__)
    flask_app.config.from_object(Config)
    CORS(
        flask_app,
        origins=['http://localhost:5173', 'http://127.0.0.1:5173'],
        supports_credentials=True,
    )
    jwt = JWTManager(flask_app)
    configure_jwt(jwt)
    init_db(flask_app)
    flask_app.register_blueprint(auth_bp, url_prefix='/api')
    flask_app.register_blueprint(admin_bp, url_prefix='/admin')
    flask_app.register_blueprint(staff_bp, url_prefix='/staff')
    flask_app.register_blueprint(user_bp, url_prefix='/user')
    return flask_app


app = create_app()

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=8000, debug=True)