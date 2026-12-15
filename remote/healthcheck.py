import os
import urllib.request

with urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '10000') + '/health', timeout=3) as response:
    if response.status != 200:
        raise SystemExit(1)
