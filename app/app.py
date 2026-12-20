"""HTTP-обёртка над калькулятором, v4: история вычислений в файле.

GET /calc?op=add&a=2&b=3  -> {"result": 5}, запись в историю
GET /history              -> последние 20 вычислений + их число
GET /stats                -> hostname, путь к файлу, сколько записей
GET /health               -> {"status": "ok"}
GET /crash                -> аварийное завершение процесса

Переменные окружения:
  DATA_DIR   каталог для history.log (по умолчанию /data).
             Если каталог не примонтирован — данные живут внутри
             контейнера и умирают вместе с ним.
"""
import datetime
import os
import socket

from flask import Flask, jsonify, request

import calculator

app = Flask(__name__)

DATA_DIR = os.getenv("DATA_DIR", "/data")
HISTORY_FILE = os.path.join(DATA_DIR, "history.log")

OPS = {
    "add": calculator.add,
    "sub": calculator.sub,
    "mul": calculator.mul,
    "div": calculator.div,
}


def append_history(line):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def read_history():
    if not os.path.exists(HISTORY_FILE):
        return []
    with open(HISTORY_FILE, encoding="utf-8") as f:
        return [line.rstrip("\n") for line in f]


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/crash")
def crash():
    os._exit(1)


@app.route("/history")
def history():
    lines = read_history()
    return jsonify(count=len(lines), last=lines[-20:])


@app.route("/stats")
def stats():
    return jsonify(
        hostname=socket.gethostname(),
        data_dir=DATA_DIR,
        history_file=HISTORY_FILE,
        file_exists=os.path.exists(HISTORY_FILE),
        count=len(read_history()),
    )


@app.route("/calc")
def calc():
    op = request.args.get("op", "add")
    if op not in OPS:
        return jsonify(error=f"unknown op: {op}"), 400
    try:
        a = float(request.args["a"])
        b = float(request.args["b"])
        result = round(OPS[op](a, b), 4)
    except (KeyError, ValueError) as e:
        return jsonify(error=str(e)), 400
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    append_history(f"{ts} {socket.gethostname()} {op} {a} {b} = {result}")
    return jsonify(hostname=socket.gethostname(), result=result)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
