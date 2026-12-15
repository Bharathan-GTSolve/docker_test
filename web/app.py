from flask import Flask, jsonify, render_template, request
from engine import calculate

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 4096

@app.get('/')
def index():
    return render_template('index.html')

@app.get('/health')
def health():
    return jsonify(status='ok')

@app.post('/api/calculate')
def compute():
    data = request.get_json(silent=True)
    try:
        if not isinstance(data, dict):
            raise ValueError('Enter a calculation.')
        return jsonify(result=calculate(data.get('expression')))
    except (ValueError, ArithmeticError):
        return jsonify(error='Invalid calculation or division by zero.'), 400

if __name__ == '__main__':
    app.run()
