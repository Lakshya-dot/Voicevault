"""Load environment variables from .env with a built-in fallback if python-dotenv is absent."""
import os

try:
    from dotenv import load_dotenv as _dotenv_load
except ImportError:
    _dotenv_load = None


def load_dotenv(dotenv_path=".env", override=False):
    if _dotenv_load is not None:
        return _dotenv_load(dotenv_path=dotenv_path, override=override)

    if not os.path.exists(dotenv_path):
        return False

    loaded = False
    with open(dotenv_path, encoding="utf-8") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[len("export "):].strip()
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and (override or key not in os.environ):
                os.environ[key] = val
                loaded = True
    return loaded
