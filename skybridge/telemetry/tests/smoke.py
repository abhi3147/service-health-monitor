import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

PORT = 18200
BASE = f"http://127.0.0.1:{PORT}"


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def aircraft(hex_code, lat, lon, alt, ground, observed_at):
    return {
        "hex": hex_code,
        "callsign": "TST" + hex_code,
        "lat": lat,
        "lon": lon,
        "alt_baro_ft": alt,
        "on_ground": ground,
        "gs_kt": 120.0,
        "baro_rate_fpm": -700.0 if not ground else None,
        "observed_at": observed_at,
    }


def main(binary):
    env = {"PORT": str(PORT), "AIRPORTS": "VOBL:13.205:77.704"}
    process = subprocess.Popen([binary], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                if call("GET", "/health")[0] == 200:
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise SystemExit("server did not start")

        airport = {"icao": "VOBL", "lat": 13.205, "lon": 77.704}
        now = time.time()
        status, body = call("POST", "/ingest", {"airport": airport, "source": "smoke", "aircraft": [aircraft("a1", 13.25, 77.75, 800, False, now), {"bad": 1}]})
        assert status == 200, (status, body)
        assert json.loads(body) == {"accepted": 1, "rejected": 1, "ignored_stale": 0}, body

        status, body = call("POST", "/ingest", {"airport": airport, "source": "smoke", "aircraft": [aircraft("a1", 13.21, 77.71, None, True, now + 5)]})
        assert status == 200, (status, body)

        status, body = call("GET", "/events?airport=VOBL")
        events = json.loads(body)
        assert status == 200 and events["count"] == 1 and events["events"][0]["type"] == "arrival", body

        status, body = call("GET", "/aircraft?airport=VOBL")
        listing = json.loads(body)
        assert listing["count"] == 1 and listing["aircraft"][0]["phase"] == "ground", body

        status, body = call("GET", "/summary")
        assert json.loads(body)["airports"][0]["events"]["arrival"] == 1, body

        status, body = call("POST", "/ingest", {"nope": True})
        assert status == 400, (status, body)

        status, body = call("GET", "/metrics")
        assert status == 200
        for needle in (
            "telemetry_ingest_batches_total 2",
            "telemetry_ingest_rejected_total 1",
            "telemetry_ingest_errors_total 1",
            'telemetry_events_total{airport="VOBL",type="arrival"} 1',
            'telemetry_tracked_aircraft{airport="VOBL"} 1',
        ):
            assert needle in body, needle

        status, body = call("GET", "/ready")
        assert status == 200 and json.loads(body)["tracked"] == 1, body
        print("smoke test passed")
    finally:
        process.terminate()
        process.wait(timeout=5)


if __name__ == "__main__":
    main(sys.argv[1])
