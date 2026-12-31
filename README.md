# Rice Doctor

AI-powered rice leaf disease detection and farmer assistance system.

## Features
- Rice-leaf image validation using MobileNetV2 (99.81% held-out test accuracy).
- Disease classification into 10 categories (91.76% held-out test accuracy).
- Confidence score and top-three predictions.
- English and Kannada farmer advisory.
- Web application and WhatsApp test integration.

## Technology
Python, TensorFlow, Keras, MobileNetV2, FastAPI, HTML, CSS and JavaScript.

## Run locally
Create a Python 3.12 virtual environment and install requirements:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Start the backend:

```powershell
python -m uvicorn api.main:app --port 8000
```

In a second terminal, start the frontend:

```powershell
python -m http.server 5500 --directory frontend
```

Website: http://127.0.0.1:5500

API: http://127.0.0.1:8000/docs

The trained models are included. The original datasets, logs, credentials, training caches and local WhatsApp message database are excluded. WhatsApp requires separate Meta test configuration.

Dataset: https://data.mendeley.com/datasets/n8jpkpfz5p/1

This is an academic prototype. The predictions are preliminary and not a substitute for confirmed agricultural diagnosis. Real-field validation and locally verified treatment advice remain future work.
