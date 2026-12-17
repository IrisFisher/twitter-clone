"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import sqlite3
import secrets
from fastapi import FastAPI, Form, Request, Query
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, RedirectResponse
from db_create import initialize_database
import datetime;
import json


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

    CREATE TABLE replies (
    id INTEGER PRIMARY KEY,
    sender_id INTEGER NOT NULL REFERENCES users(id),
    message TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT current_timestamp,
    edited_at TIMESTAMP,
    reply_to INTEGER NOT NULL,
    );
    """

    @app.get('/', response_class=HTMLResponse)
    def home(request: Request):
        token = request.cookies.get('session')
        username = sessions.get(token)
        with connect(request) as db:
            rows = []
            replies = []
            user = {}
            #db.execute("CREATE TABLE replies (id INTEGER PRIMARY KEY, sender_id INTEGER NOT NULL REFERENCES users(id), message TEXT NOT NULL, created_at TIMESTAMP NOT NULL DEFAULT current_timestamp, edited_at TIMESTAMP, reply_to INTEGER NOT NULL);")
            for row in (db.execute(
                        "SELECT messages.id, messages.message, messages.created_at, users.username, users.age, messages.edited_at FROM messages JOIN users ON messages.sender_id = users.id ORDER BY messages.created_at DESC",
                        ).fetchall()):
                rows.append({'message_id': row[0], 'message': row[1], 'timestamp': row[2], 'author': row[3], 'author_age': row[4],'edited_at': row[5]})
            for row in (db.execute(
                "SELECT username, age FROM users WHERE username = ?", [username]
            )):
                user = ({'username': row[0], 'age': row[1]})
            for row in (db.execute("SELECT replies.id, replies.message, replies.created_at, replies.reply_to, users.username, replies.edited_at FROM replies JOIN users ON replies.sender_id = users.id ORDER BY replies.reply_to DESC, replies.created_at ASC")):
                replies.append({'reply_id': row[0], 'message': row[1], 'timestamp': row[2], 'reply_to': row[3], 'author': row[4], 'edited_at': row[5]})
        return templates.TemplateResponse(request=request, name='index.html', context={'messages': rows, 'replies': replies,'logged_in': username is not None, 'user': user if user else None, 'editing': ['','']})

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
    def create_user_form(request: Request):
        token = request.cookies.get('session')
        username = sessions.get(token)
        return templates.TemplateResponse(
            request=request, name='create_user.html', context={"logged_in": username is not None})
    
    
    @app.post('/create_user', response_class=HTMLResponse)
    def create_user(request: Request, username: str = Form(''), password: str = Form(''), confirm: str = Form('')):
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
    def create_message_form(request: Request):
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
    def create_message(request: Request, message: str = Form('')):
        if message:
            token = request.cookies.get('session')
            username = sessions.get(token)
            if username:
                with connect(request) as db:
                    sender_id = (db.execute("SELECT id from users WHERE username = ?",[username]).fetchone())[0]
                    db.execute("INSERT INTO messages (sender_id, message) VALUES (?, ?)", (sender_id, message))
                    for row in(db.execute("SELECT sender_id, message FROM messages")):
                        print(row[0],row[1])
                    db.commit()
            else:
                print("not logged in")
        response = RedirectResponse('/', status_code=303)
        return response

    @app.post('/delete', response_class=HTMLResponse)
    def delete_post(request: Request, delete: str = Form('')):
        delete = (delete.split())
        token = request.cookies.get('session')
        username = sessions.get(token)
        with connect(request) as db:
            if delete[0] == 'message':
                post_author = (db.execute("SELECT users.username, messages.id FROM messages JOIN users ON messages.sender_id = users.id WHERE messages.id = ?",[delete[1]]).fetchone())[0]
                print(post_author)
                if username == post_author:
                    db.execute("DELETE FROM messages WHERE id = ?", [delete[1]])
                    db.commit()
            else:
                post_author = (db.execute("SELECT users.username, replies.id FROM replies JOIN users ON replies.sender_id = users.id WHERE replies.id = ?",[delete[1]]).fetchone())[0]
                print(post_author)
                if username == post_author:
                    db.execute("DELETE FROM replies WHERE id = ?", [delete[1]])
                    db.commit()
        response = RedirectResponse('/', status_code=303)
        return response

    @app.post('/call_edit', response_class=HTMLResponse)
    def call_edit(request: Request, edit: str = Form('')):
        edit = (edit.split())
        edit = [edit[0], int(edit[1])]
        token = request.cookies.get('session')
        username = sessions.get(token)
        with connect(request) as db:
            if edit[0] == 'message':
                post_author = (db.execute("SELECT users.username, messages.id FROM messages JOIN users ON messages.sender_id = users.id WHERE messages.id = ?",[edit[1]]).fetchone())[0]
            else:
                post_author = (db.execute("SELECT users.username, replies.id FROM replies JOIN users ON replies.sender_id = users.id WHERE replies.id = ?",[edit[1]]).fetchone())[0]
            print(post_author)
            print(username)
            print(username == post_author)
            if username == post_author:
                with connect(request) as db:
                    rows = []
                    replies =[]
                    user = {}
                    for row in (db.execute(
                                "SELECT messages.id, messages.message, messages.created_at, users.username, users.age, messages.edited_at FROM messages JOIN users ON messages.sender_id = users.id ORDER BY messages.created_at DESC",
                                ).fetchall()):
                        rows.append({'message_id': row[0], 'message': row[1], 'timestamp': row[2], 'author': row[3], 'author_age': row[4],'edited_at': row[5]})
                    for row in (db.execute(
                        "SELECT username, age FROM users WHERE username = ?", [username]
                    )):
                        user = ({'username': row[0], 'age': row[1]})
                    for row in (db.execute("SELECT replies.id, replies.message, replies.created_at, replies.reply_to, users.username, replies.edited_at FROM replies JOIN users ON replies.sender_id = users.id ORDER BY replies.reply_to DESC, replies.created_at ASC")):
                        replies.append({'reply_id': row[0], 'message': row[1], 'timestamp': row[2], 'reply_to': row[3], 'author': row[4], 'edited_at': row[5]})
                return templates.TemplateResponse(request=request, name='index.html', context={'messages': rows, 'replies': replies, 'logged_in': username is not None, 'user': user if user else None, 'editing': edit})
            else:
                return(RedirectResponse('/', status_code=303))

    
    @app.post('/complete_edit', response_class=HTMLResponse)
    def complete_edit(request: Request, edited_message: str = Form(''), save_edit: str = Form(''), cancel_edit: str = Form('')):
        token = request.cookies.get('session')
        username = sessions.get(token)
        with connect(request) as db:
            user = {}
            if save_edit and edited_message:
                with connect(request) as db:
                    if (save_edit.split())[0] == 'message':
                        post_author = (db.execute("SELECT users.username, messages.id FROM messages JOIN users ON messages.sender_id = users.id WHERE messages.id = ?",[(save_edit.split())[1]]).fetchone())[0]
                        if username == post_author:
                            db.execute("UPDATE messages SET message = ?, edited_at = CONCAT('Edited: ', current_timestamp) WHERE id = ?", (edited_message, (save_edit.split())[1]))
                    else:
                        post_author = (db.execute("SELECT users.username, replies.id FROM replies JOIN users ON replies.sender_id = users.id WHERE replies.id = ?",[(save_edit.split())[1]]).fetchone())[0]
                        if username == post_author:
                            db.execute("UPDATE replies SET message = ?, edited_at = CONCAT('Edited: ', current_timestamp) WHERE id = ?", (edited_message, (save_edit.split())[1]))
                    db.commit()
            if cancel_edit:
                print("canceling")
        return(RedirectResponse('/', status_code=303))


    @app.get('/search', response_class=HTMLResponse)
    def search(request: Request, q: str = Query('')):
        token = request.cookies.get('session')
        username = sessions.get(token)
        print(q)
        with connect(request) as db:
            rows = []
            replies = []
            user = {}
            query = '%' + q + '%'
            for row in (db.execute(
                        "SELECT messages.id, messages.message, messages.created_at, users.username, users.age, messages.edited_at FROM messages JOIN users ON messages.sender_id = users.id WHERE messages.message LIKE ? ORDER BY messages.created_at DESC",
                        [query]).fetchall()):
                rows.append({'message_id': row[0], 'message': row[1], 'timestamp': row[2], 'author': row[3], 'author_age': row[4],'edited_at': row[5]})
            for row in (db.execute(
                "SELECT username, age FROM users WHERE username = ?", [username]
            )):
                user = ({'username': row[0], 'age': row[1]})
            for row in (db.execute("SELECT replies.id, replies.message, replies.created_at, replies.reply_to, users.username, replies.edited_at FROM replies JOIN users ON replies.sender_id = users.id ORDER BY replies.reply_to DESC, replies.created_at ASC")):
                replies.append({'reply_id': row[0], 'message': row[1], 'timestamp': row[2], 'reply_to': row[3], 'author': row[4], 'edited_at': row[5]})
        return templates.TemplateResponse(request=request, name='search.html', context={'messages': rows, 'replies': replies, 'logged_in': username is not None, 'user': user if user else None, 'editing': ['','']})


    @app.post('/call_reply', response_class=HTMLResponse)
    def call_reply(request: Request, reply: str = Form('')):
        token = request.cookies.get('session')
        username = sessions.get(token)
        with connect(request) as db:
            with connect(request) as db:
                rows = []
                replies = []
                user = {}
                if username:
                    for row in (db.execute(
                                "SELECT messages.id, messages.message, messages.created_at, users.username, users.age, messages.edited_at FROM messages JOIN users ON messages.sender_id = users.id ORDER BY messages.created_at DESC",
                                ).fetchall()):
                        rows.append({'message_id': row[0], 'message': row[1], 'timestamp': row[2], 'author': row[3], 'author_age': row[4],'edited_at': row[5]})
                    for row in (db.execute(
                        "SELECT username, age FROM users WHERE username = ?", [username]
                    )):
                        user = ({'username': row[0], 'age': row[1]})
                    for row in (db.execute("SELECT replies.id, replies.message, replies.created_at, replies.reply_to, users.username, replies.edited_at FROM replies JOIN users ON replies.sender_id = users.id ORDER BY replies.reply_to DESC, replies.created_at ASC")):
                        replies.append({'reply_id': row[0], 'message': row[1], 'timestamp': row[2], 'reply_to': row[3], 'author': row[4], 'edited_at': row[5]})
            return templates.TemplateResponse(request=request, name='index.html', context={'messages': rows, 'replies': replies, 'logged_in': username is not None, 'user': user if user else None, 'replying': int(reply), 'editing':['','']})

    
    @app.post('/complete_reply', response_class=HTMLResponse)
    def complete_reply(request: Request, reply: str = Form(''), save_reply: str = Form(''), cancel_reply: str = Form('')):
        token = request.cookies.get('session')
        username = sessions.get(token)
        with connect(request) as db:
            
            print(reply)
            if save_reply and reply:
                with connect(request) as db:
                    sender_id = (db.execute("SELECT id from users WHERE username = ?",[username]).fetchone())[0]
                    if username:
                        db.execute("INSERT INTO replies (sender_id, message, created_at, reply_to) VALUES (?,?,current_timestamp,?)", (sender_id, reply, save_reply))
                        db.commit()
            if cancel_reply:
                print("canceling")
        return(RedirectResponse('/', status_code=303))
    
    return app


app = create_app()