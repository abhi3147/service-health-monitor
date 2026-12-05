import time
import urllib.error
import urllib.request


def handler(event, context):
    url = event["url"]
    method = event.get("method", "GET")
    timeout = float(event.get("timeout", 5))
    request = urllib.request.Request(url, method=method, headers={"User-Agent": "healthmon-probe/1.0"})
    status = None
    error = None
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            response.read(1024)
    except urllib.error.HTTPError as exc:
        status = exc.code
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    latency_ms = (time.perf_counter() - start) * 1000
    return {"status_code": status, "latency_ms": round(latency_ms, 2), "error": error}
