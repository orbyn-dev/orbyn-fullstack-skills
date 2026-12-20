"""Parse the same run identity for coordination and evidence checks."""
import json


FIELDS = "revision base selection dependencies toolchain fixture platform provider policy mode".split()


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def read_object(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def identity(data):
    if not isinstance(data, dict) or not set(FIELDS).issubset(data):
        raise ValueError("Supply the required input fields: " + ", ".join(FIELDS))
    if not all(key.strip() and isinstance(value, str) and value.strip()
               for key, value in data.items()):
        raise ValueError("Each input name and value must be a nonempty string")
    return data
