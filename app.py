# app.py
import os
import json
import subprocess
import time
from flask import Flask, jsonify, request, Response, send_from_directory

app = Flask(__name__, static_folder='templates', static_url_path='')

# Default base directory = folder where this script resides
DEFAULT_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ORDER_FILE_NAME = '.script_order.json'
SEQUENCES_FILE_NAME = '.script_sequences.json'
CUSTOM_SEQUENCES_FILE_NAME = '.custom_sequences.json'

@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')

# ── Scripts Listing & Ordering ─────────────────────────────────────────────

@app.route('/scripts')
def list_scripts():
    base = request.args.get('basedir', '').strip() or DEFAULT_BASE_DIR
    base = os.path.abspath(base)
    if not os.path.isdir(base):
        return jsonify(error=f"Not a directory: {base}")

    try:
        files = [
            f for f in os.listdir(base)
            if os.path.isfile(os.path.join(base, f)) and
               f.lower().endswith(('.py', '.exe'))
        ]
        order_path = os.path.join(base, ORDER_FILE_NAME)
        if os.path.exists(order_path):
            with open(order_path, 'r', encoding='utf-8') as fp:
                saved_list = json.load(fp)
            ordered = [f for f in saved_list if f in files]
            remaining = sorted(f for f in files if f not in saved_list)
            files = ordered + remaining
        else:
            files.sort(key=lambda x: x.lower())

        return jsonify(files)
    except Exception as e:
        return jsonify(error=str(e)), 500

@app.route('/scripts/order', methods=['POST'])
def save_order():
    data = request.get_json() or {}
    base = data.get('basedir', '').strip() or DEFAULT_BASE_DIR
    base = os.path.abspath(base)
    if not os.path.isdir(base):
        return jsonify(error=f"Not a directory: {base}"), 400

    order = data.get('order')
    if not isinstance(order, list):
        return jsonify(error="Missing or invalid 'order' array"), 400

    actual = {
        f for f in os.listdir(base)
        if os.path.isfile(os.path.join(base, f)) and f.lower().endswith(('.py', '.exe'))
    }
    if any(name not in actual for name in order):
        return jsonify(error="One or more script names are invalid"), 400

    try:
        with open(os.path.join(base, ORDER_FILE_NAME), 'w', encoding='utf-8') as fp:
            json.dump(order, fp, indent=2)
        return jsonify(success=True)
    except Exception as e:
        return jsonify(error=str(e)), 500

# ── Run Single Script ──────────────────────────────────────────────────────

@app.route('/run')
def run_script():
    script = request.args.get('script', '')
    base = request.args.get('basedir', '').strip() or DEFAULT_BASE_DIR
    base = os.path.abspath(base)
    if not os.path.isdir(base):
        return jsonify(error=f"Not a directory: {base}"), 400

    script_name = os.path.basename(script)
    script_path = os.path.join(base, script_name)
    if not os.path.exists(script_path):
        return jsonify(error='Script not found'), 404

    def generate():
        proc = subprocess.Popen(
            ['python', script_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        for line in proc.stdout:
            yield f"data: {line.rstrip()}\n\n"
        proc.wait()
        yield f"data: === Process exited with code {proc.returncode} ===\n\n"

    return Response(generate(), mimetype='text/event-stream')

# ── Sequences (with delays) ─────────────────────────────────────────────────

@app.route('/sequences')
def list_sequences():
    base = request.args.get('basedir', '').strip() or DEFAULT_BASE_DIR
    base = os.path.abspath(base)
    file_path = os.path.join(base, SEQUENCES_FILE_NAME)
    if os.path.exists(file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as fp:
                data = json.load(fp)
            return jsonify(data)
        except Exception as e:
            return jsonify(error=str(e)), 500
    else:
        return jsonify({})

@app.route('/sequences', methods=['POST'])
def save_sequences():
    data = request.get_json() or {}
    base = data.get('basedir', '').strip() or DEFAULT_BASE_DIR
    base = os.path.abspath(base)
    sequences = data.get('sequences')
    if not isinstance(sequences, dict):
        return jsonify(error="Missing or invalid 'sequences' object"), 400

    try:
        with open(os.path.join(base, SEQUENCES_FILE_NAME), 'w', encoding='utf-8') as fp:
            json.dump(sequences, fp, indent=2)
        return jsonify(success=True)
    except Exception as e:
        return jsonify(error=str(e)), 500

@app.route('/run_sequence')
def run_sequence():
    name = request.args.get('sequence', '')
    base = request.args.get('basedir', '').strip() or DEFAULT_BASE_DIR
    base = os.path.abspath(base)
    seq_path = os.path.join(base, SEQUENCES_FILE_NAME)

    if not name:
        return jsonify(error='Missing sequence name'), 400
    if not os.path.exists(seq_path):
        return jsonify(error='No sequences defined'), 404

    try:
        with open(seq_path, 'r', encoding='utf-8') as fp:
            sequences = json.load(fp)
    except Exception as e:
        return jsonify(error=str(e)), 500

    if name not in sequences:
        return jsonify(error='Sequence not found'), 404

    steps = sequences[name]

    def generate():
        for idx, step in enumerate(steps):
            script_name = step.get('script')
            delay = step.get('delay', 0)
            yield f"data: === Running step {idx+1}/{len(steps)}: {script_name} ===\n\n"

            script_path = os.path.join(base, script_name)
            if not os.path.exists(script_path):
                yield f"data: Error: Script not found: {script_name}\n\n"
            else:
                proc = subprocess.Popen(
                    ['python', script_path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )
                for line in proc.stdout:
                    yield f"data: {line.rstrip()}\n\n"
                proc.wait()
                yield f"data: === Process exited with code {proc.returncode} ===\n\n"

            if delay and idx < len(steps) - 1:
                yield f"data: === Waiting {delay} seconds before next step ===\n\n"
                time.sleep(delay)

        yield f"data: === Sequence '{name}' completed ===\n\n"

    return Response(generate(), mimetype='text/event-stream')

# ── Custom Sequences (no timers) ───────────────────────────────────────────

@app.route('/custom_sequences')
def list_custom_sequences():
    base = request.args.get('basedir', '').strip() or DEFAULT_BASE_DIR
    base = os.path.abspath(base)
    file_path = os.path.join(base, CUSTOM_SEQUENCES_FILE_NAME)
    if os.path.exists(file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as fp:
                data = json.load(fp)
            return jsonify(data)
        except Exception as e:
            return jsonify(error=str(e)), 500
    else:
        return jsonify({})

@app.route('/custom_sequences', methods=['POST'])
def save_custom_sequences():
    data = request.get_json() or {}
    base = data.get('basedir', '').strip() or DEFAULT_BASE_DIR
    base = os.path.abspath(base)
    custom_seqs = data.get('custom_sequences')
    if not isinstance(custom_seqs, dict):
        return jsonify(error="Missing or invalid 'custom_sequences' object"), 400

    try:
        with open(os.path.join(base, CUSTOM_SEQUENCES_FILE_NAME), 'w', encoding='utf-8') as fp:
            json.dump(custom_seqs, fp, indent=2)
        return jsonify(success=True)
    except Exception as e:
        return jsonify(error=str(e)), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
