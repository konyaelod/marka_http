
"""
Egyszerű teszt szerver a helper teszteléséhez.

Futtatás például:
  python server.py --host 0.0.0.0 --port 8080 --fail-rate 0.1 --delay-ms 200

Viselkedés:
- POST /api/gyif/speed/bulk
  - vár egy JSON tömböt (vagy egyetlen JSON objektumot)
  - visszaad egy JSON objektumot: {"results": [{"status": "ok" | "error", "message": "..."} , ...]}
  - a hibaarány és késleltetés paraméterezhető
- POST /api/gyif/speed
  - elfogad egyetlen objektumot és hasonló választ ad vissza
- GET /health visszaad 200 OK
"""
from flask import Flask, request, jsonify
import argparse
import time
import random
import logging

app = Flask(__name__)
logger = logging.getLogger("testserver")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# runtime parameters (feltöltve a main-ből)
CONF = {
    "fail_rate": 0.0,   # 0..1, egyes elemek véletlenszerűen hibát adnak
    "delay_ms": 0,      # késleltetés minden kérésnél (ms)
    "partial_mode": True, # ha True, ad per-item státuszt; ha False, csak 200/500
    "random_seed": None
}

def simulate_response_for_items(items):
    """
    items: lista objektumok
    visszatér: results lista (azonos hosszúságú) dict-ekkel: {"status":"ok"|"error", "message":...}
    """
    results = []
    for itm in items:
        r = random.random()
        if r < CONF["fail_rate"]:
            results.append({"status": "error", "message": "simulated error"})
        else:
            results.append({"status": "ok", "message": "processed"})
    return results

@app.route("/health", methods=["GET"])
def health():
    return "OK", 200

@app.route("/api/gyif/speed/bulk", methods=["POST"])
def bulk_speed():
    # optional delay
    if CONF["delay_ms"] and CONF["delay_ms"] > 0:
        time.sleep(CONF["delay_ms"] / 1000.0)

    try:
        data = request.get_json(force=True)
    except Exception as e:
        logger.error("Invalid JSON: %s", e)
        return jsonify({"error": "invalid json"}), 400

    # Print the received data, each element on a new line if it's a list
    if isinstance(data, list):
        print("Received data (array):")
        for idx, item in enumerate(data):
            print(f"  [{idx}]: {item}")
    else:
        print("Received data:", data)
    # normalize to list
    if isinstance(data, list):
        items = data
    else:
        items = [data]

    logger.info("Received bulk request: %d items", len(items))

    if CONF["partial_mode"]:
        results = simulate_response_for_items(items)
        # válasz formátum: {"results":[...]}
        return jsonify({"results": results}), 200
    else:
        # ha partial_mode off, csak siker vagy hiba (ha bármelyik elem hibát kapott -> 500)
        results = simulate_response_for_items(items)
        any_error = any(r["status"] == "error" for r in results)
        if any_error:
            return jsonify({"error": "one or more items failed", "results": results}), 500
        else:
            return jsonify({"message": "all ok"}), 200

@app.route("/api/gyif/speed", methods=["POST"])
def single_speed():
    # accept single request, behave similarly
    if CONF["delay_ms"] and CONF["delay_ms"] > 0:
        time.sleep(CONF["delay_ms"] / 1000.0)

    try:
        data = request.get_json(force=True)
    except Exception as e:
        logger.error("Invalid JSON: %s", e)
        return jsonify({"error": "invalid json"}), 400

    # Print the received data, each element on a new line if it's a list
    if isinstance(data, list):
        print("Received data (array):")
        for idx, item in enumerate(data):
            print(f"  [{idx}]: {item}")
    else:
        print("Received data:", data)
    logger.info("Received single request")

    # simulate one item
    r = random.random()
    if r < CONF["fail_rate"]:
        return jsonify({"status": "error", "message": "simulated error"}), 500
    else:
        return jsonify({"status": "ok", "message": "processed"}), 200
    
@app.route("/api/gyif/start", methods=["POST"])
def single_start():
    # accept single request, behave similarly
    if CONF["delay_ms"] and CONF["delay_ms"] > 0:
        time.sleep(CONF["delay_ms"] / 1000.0)

    try:
        data = request.get_json(force=True)
    except Exception as e:
        logger.error("Invalid JSON: %s", e)
        return jsonify({"error": "invalid json"}), 400

    # Print the received data, each element on a new line if it's a list
    if isinstance(data, list):
        print("Received data (array):")
        for idx, item in enumerate(data):
            print(f"  [{idx}]: {item}")
    else:
        print("Received data:", data)
    logger.info("Received single request")

    # simulate one item
    r = random.random()
    if r < CONF["fail_rate"]:
        return jsonify({"status": "error", "message": "simulated error"}), 500
    else:
        return jsonify({"status": "ok", "message": "processed"}), 200

    
@app.route("/api/gyif/stop", methods=["POST"])
def single_stop():
    # accept single request, behave similarly
    if CONF["delay_ms"] and CONF["delay_ms"] > 0:
        time.sleep(CONF["delay_ms"] / 1000.0)

    try:
        data = request.get_json(force=True)
    except Exception as e:
        logger.error("Invalid JSON: %s", e)
        return jsonify({"error": "invalid json"}), 400

    # Print the received data, each element on a new line if it's a list
    if isinstance(data, list):
        print("Received data (array):")
        for idx, item in enumerate(data):
            print(f"  [{idx}]: {item}")
    else:
        print("Received data:", data)
    logger.info("Received single request")

    # simulate one item
    r = random.random()
    if r < CONF["fail_rate"]:
        return jsonify({"status": "error", "message": "simulated error"}), 500
    else:
        return jsonify({"status": "ok", "message": "processed"}), 200
    
@app.route("/api/gyif/fstop", methods=["POST"])
def single_fstop():
    # accept single request, behave similarly
    if CONF["delay_ms"] and CONF["delay_ms"] > 0:
        time.sleep(CONF["delay_ms"] / 1000.0)

    try:
        data = request.get_json(force=True)
    except Exception as e:
        logger.error("Invalid JSON: %s", e)
        return jsonify({"error": "invalid json"}), 400

    # Print the received data, each element on a new line if it's a list
    if isinstance(data, list):
        print("Received data (array):")
        for idx, item in enumerate(data):
            print(f"  [{idx}]: {item}")
    else:
        print("Received data:", data)
    logger.info("Received single request")

    # simulate one item
    r = random.random()
    if r < CONF["fail_rate"]:
        return jsonify({"status": "error", "message": "simulated error"}), 500
    else:
        return jsonify({"status": "ok", "message": "processed"}), 200

def parse_args():
    p = argparse.ArgumentParser(description="Simple test server for helper")
    p.add_argument("--host", default="127.0.0.1", help="Host to bind (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=8080, help="Port (default 8080)")
    p.add_argument("--fail-rate", type=float, default=0.0, help="Per-item fail rate (0..1)")
    p.add_argument("--delay-ms", type=int, default=0, help="Simulated delay per request in ms")
    p.add_argument("--partial-mode", action="store_true", help="Return per-item results (default off if not specified)")
    p.add_argument("--seed", type=int, default=None, help="Random seed for reproducible failures")
    return p.parse_args()

def main():
    args = parse_args()
    CONF["fail_rate"] = max(0.0, min(1.0, args.fail_rate))
    CONF["delay_ms"] = max(0, args.delay_ms)
    CONF["partial_mode"] = bool(args.partial_mode)
    CONF["random_seed"] = args.seed
    if args.seed is not None:
        random.seed(args.seed)
    logger.info("Starting test server on %s:%d (fail_rate=%.3f delay_ms=%d partial_mode=%s)",
                args.host, args.port, CONF["fail_rate"], CONF["delay_ms"], CONF["partial_mode"])
    app.run(host=args.host, port=args.port, debug=False)

if __name__ == "__main__":
    main()