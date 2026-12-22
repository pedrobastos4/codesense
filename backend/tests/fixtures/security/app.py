import subprocess

import jwt
import yaml


def find_user(cursor, name):
    cursor.execute(f"SELECT * FROM users WHERE name = '{name}'")
    return cursor.fetchone()


def ping(host):
    return subprocess.run("ping -c 1 " + host, shell=True)


def read_token(token):
    return jwt.decode(token, options={"verify_signature": False})


def load(text):
    return yaml.load(text, Loader=yaml.Loader)


def safe(cursor, name):
    cursor.execute("SELECT * FROM users WHERE name = %s", (name,))
    return subprocess.run(["ls", "-la"])
