# AI WasteSense

Intelligent real-time waste identification, tracking, hardware segregation, and monitoring platform powered by YOLO26, FastAPI, React + TypeScript, and Arduino/Serial conveyor actuation.

## Project Structure

- `config/` — Waste taxonomy & 3-tier confidence gating (`waste_taxonomy.py`), dataset YAML (`dataset.yaml`).
- `src/` — YOLO training (`train.py`), evaluation (`evaluate.py`), dataset split/augmentation (`split_dataset.py`, `augment_dataset.py`), camera streaming (`camera_stream.py`), ROI deduplication (`zone_tracker.py`), and central runtime controller (`central_controller.py`).
- `hardware/` — Serial hardware abstraction (`hardware_controller.py`) and Arduino firmware (`wastesense_firmware.ino`).
- `backend/` — FastAPI REST & WebSocket API (`app/main.py`), SQLAlchemy models (`app/models.py`), JWT admin auth (`app/auth.py`).
- `frontend/` — Vite + React + TypeScript + Tailwind dashboard (`src/App.tsx`, `src/pages/*`).
- `models/` — Trained YOLO26n weights (`wastesense_best.pt`, 21 waste classes).

## Setup & Running Locally

### 1. Backend API (FastAPI)

```bash
cd backend
cp .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

API docs are available at `http://127.0.0.1:8000/docs`.

### 2. Frontend Dashboard (React + Vite)

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

### 3. Central AI & Hardware Controller

From the repository root:

```bash
pip install -r requirements.txt
# Simulated hardware (no Arduino required)
python src/central_controller.py --simulate

# With physical Arduino connected on COM3
python src/central_controller.py --port COM3
```

### 4. Model Evaluation

```bash
python src/evaluate.py
```
