"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import sqlite3
import secrets
from fastapi import FastAPI, Form, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, RedirectResponse
from db_create import initialize_database
import datetime;

HERE = Path(__file__).resolve().parent
sessions = {}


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

def are_credentials_good(username, password, request):
    with connect(request) as db:
        row = db.execute(
            'SELECT count(*) FROM users WHERE username = ? AND password = ?',
            [username, password]).fetchone()
    return row[0] > 0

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
        token = request.cookies.get('session')
        username = sessions.get(token)
        with connect(request) as db:
            rows = []
            user = {}
            for row in (db.execute(
                        "SELECT messages.id, messages.message, messages.created_at, users.username, users.age FROM messages JOIN users ON messages.sender_id = users.id ORDER BY messages.created_at DESC",
                        ).fetchall()):
                rows.append({'message_id': row[0], 'message': row[1], 'timestamp': row[2], 'author': row[3], 'author_age': row[4]})
            for row in (db.execute(
                "SELECT username, age FROM users WHERE username = ?", [username]
            )):
                user = ({'username': row[0], 'age': row[1]})
        return templates.TemplateResponse(request=request, name='index.html', context={'messages': rows, 'logged_in': username is not None, 'user': user if user else None})

    @app.get('/login', response_class=HTMLResponse)
    def login_form(request: Request):
        return templates.TemplateResponse(
            request=request, name='login.html', context={})

    @app.post('/login', response_class=HTMLResponse)
    def login(request: Request, username: str = Form(''), password: str = Form('')):
        if not are_credentials_good(username, password, request):
            return templates.TemplateResponse(
                request=request, name='login.html', context={'bad_credentials': True})

        token = secrets.token_urlsafe(32)
        sessions[token] = username
        response = RedirectResponse('/', status_code=303)
        response.set_cookie('session', token, httponly=True, samesite='lax')
        return response


    @app.get('/logout', response_class=HTMLResponse)
    def logout(request: Request):
        token = request.cookies.get('session')
        if token in sessions:
            del sessions[token]
        response = RedirectResponse('/', status_code=303)
        response.delete_cookie('session')
        return response

    @app.get('/create_user', response_class=HTMLResponse)
    def login_form(request: Request):
        return templates.TemplateResponse(
            request=request, name='create_user.html', context={})
    
    
    @app.post('/create_user', response_class=HTMLResponse)
    def login(request: Request, username: str = Form(''), password: str = Form(''), confirm: str = Form('')):
        with connect(request) as db:
            if db.execute("SELECT username FROM users WHERE username = ?",[username]).fetchall():
                return templates.TemplateResponse(
                    request=request, name='create_user.html', context={'user_in_use': True}) 
        if not (username or password or confirm):
            return templates.TemplateResponse(
                request=request, name='create_user.html', context={'field_not_filled': True}
            )
        if not password == confirm:
            return templates.TemplateResponse(
                request=request, name='create_user.html', context={'passwords_dont_match': True}
            )
        with connect(request) as db:
            db.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, password))
            db.commit()
        
        response = RedirectResponse('/login', status_code=303)
        return(response)

    @app.get('/create_message', response_class=HTMLResponse)
    def login_form(request: Request):
        token = request.cookies.get('session')
        username = sessions.get(token)
        with connect(request) as db:
            user = {}
            for row in (db.execute(
                "SELECT username, age FROM users WHERE username = ?", [username]
            )):
                user = ({'username': row[0], 'age': row[1]})
        return templates.TemplateResponse(
            request=request, name='create_message.html', context={"logged_in": username is not None, 'user': user if user else None})

    @app.post('/create_message', response_class=HTMLResponse)
    def login(request: Request, message: str = Form('')):
        if message:
            token = request.cookies.get('session')
            username = sessions.get(token)
            if username:
                with connect(request) as db:
                    print(username)
                    sender_id = (db.execute("SELECT id from users WHERE username = ?",[username]).fetchone())[0]
                    db.execute("INSERT INTO messages (sender_id, message) VALUES (?, ?)", (sender_id, message))
                    for row in(db.execute("SELECT sender_id, message FROM messages")):
                        print(row[0],row[1])
                    db.commit()
            else:
                print("not logged in")
        response = RedirectResponse('/', status_code=303)
        return response
    
    # Add the five HTML routes here, before return app.
    # Use connect(request) whenever a route needs the database.
    # Use templates.TemplateResponse to render your HTML files.

    return app


app = create_app()