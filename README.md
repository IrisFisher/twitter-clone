# Starter files

Follow the [lab instructions](https://csci40.rtealwitter.com/backend/lab.html).


This project allows you to displays a home feed [5], create an account [5], login [5], logout [5], post [5], reply to other users [5], edit or delete your posts [5] and search messages [5].

Render link: https://message-board-y3eg.onrender.com

Install requirments, intilize database and run server

```
python -m pip install -r requirements.txt
python db_create.py
python -m uvicorn app:app --reload
```


Run tests:

```
python -m pytest
```

Sample accounts and posts are created after a Render reset automatically from test_setup.py.