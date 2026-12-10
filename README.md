# Inventory Bot

Inventory Bot combines SciPy mixed-integer optimization with UiPath RPA to automate spare-parts procurement under an SGD 18,000 budget. A Flask portal displays submitted orders, spend, and urgent contract alerts.

## Demo

[![Inventory Bot demo](assets/demo.gif)](assets/demo.mp4)

Click the preview to watch the MP4.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python optimize_orders.py
python portal.py
```

Open `http://127.0.0.1:5000`, then run `Main.xaml` in UiPath Studio. The workflow reads `recommended_orders.csv` and submits each recommendation through Safari using extension-backed `webctrl` selectors, not Computer Vision. Update the Python Scope interpreter/library path for your machine if needed.

## Test

```bash
python -m unittest -v
```
