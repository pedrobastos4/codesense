import os
import json


def BadName(items=[]):
    unused = 1
    try:
        return json.dumps(items)
    except:
        pass


def _never_called():
    return 42


print(BadName())
