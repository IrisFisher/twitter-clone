"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import sqlite3
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from db_create import initialize_database

HERE = Path(__file__).resolve().parent


@contextmanager
def connect(request):
    """Use with connect(request) as db to save changes and close the connection."""
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_app(database_path="social.db"):
    # Initialization waits until the server or TestClient starts this app.
    # Importing this module does not open the normal database.
    @asynccontextmanager
    async def lifespan(app):
        initialize_database(app.state.database_path)
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.database_path = Path(database_path).resolve()
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")

    @app.get("/health")
    def health():
        return {"status": "ready"}

    """
    CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        username TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL,
        age INTEGER
    );

    CREATE TABLE messages (
        id INTEGER PRIMARY KEY,
        sender_id INTEGER NOT NULL REFERENCES users(id),
        message TEXT NOT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT current_timestamp
    );
    """

    @app.get('/', response_class=HTMLResponse)
    def home(request: Request):
        with connect(request) as db:
            rows = []
            for row in (db.execute(
                        "SELECT messages.id, messages.message, messages.created_at, users.username, users.age FROM messages JOIN users ON messages.sender_id = users.id ORDER BY messages.created_at DESC",
                        ).fetchall()):
                rows.append({'message_id': row[0], 'message': row[1], 'timestamp': row[2], 'author': row[3], 'author_age': row[4]})
        return templates.TemplateResponse(request=request, name='index.html', context={'messages': rows})

    @app.get('/login', response_class=HTMLResponse)
    def login_form(request: Request):
        return templates.TemplateResponse(
            request=request, name='login.html', context={})

    @app.get('/logout', response_class=HTMLResponse)
    def login_form(request: Request):
        return templates.TemplateResponse(
            request=request, name='logout.html', context={})

    @app.get('/create_message', response_class=HTMLResponse)
    def login_form(request: Request):
        return templates.TemplateResponse(
            request=request, name='create_message.html', context={})

    @app.get('/create_user', response_class=HTMLResponse)
    def login_form(request: Request):
        return templates.TemplateResponse(
            request=request, name='create_user.html', context={})
    
    # Add the five HTML routes here, before return app.
    # Use connect(request) whenever a route needs the database.
    # Use templates.TemplateResponse to render your HTML files.

    return app



app = create_app()
