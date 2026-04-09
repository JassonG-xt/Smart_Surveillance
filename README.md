# Smart Surveillance System

An end-to-end video surveillance prototype built on top of YOLOv8, FastAPI, and React. The project couples a real-time inference backend with a dashboard-style frontend to visualise detections, display statistics, and surface anomaly alerts.

## Project Layout
```
smart_surveillance_system/
|-- backend/                # FastAPI application, model runner, persistence
|   |-- app/
|   |   |-- detection_service.py
|   |   |-- main.py
|   |   |-- databasemodels/
|   |   \-- utils/
|   |-- Dockerfile
|   \-- requirements.txt
|-- frontend/               # React single page application
|   |-- src/
|   |   |-- App.js
|   |   \-- components/
|   |-- Dockerfile
|   \-- package.json
|-- data/                   # Mounted data directories (videos/models/logs)
|-- docker-compose.yml      # Local orchestration stack
|-- nginx.conf              # Reverse proxy for combined deployment
|-- test_system.py          # Legacy smoke tests
\-- test_system_enhanced.py # Comprehensive backend smoke tests
```

## Key Features
- Real-time detection pipeline with YOLOv8 and OpenCV.
- WebSocket streaming of annotated frames, metadata, and anomaly hints.
- FastAPI backend with PostgreSQL persistence via SQLAlchemy models.
- React dashboard with live feed preview, statistics, and configurable thresholds.
- Docker Compose stack bundling backend, frontend, PostgreSQL, Redis, and Nginx.

## Getting Started
1. **Install dependencies**
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. **Provide model & sample video**
   - Place your YOLO weights at the project root (default path resolves to `smart_surveillance_system/yolov8n.pt`).
   - Drop a test clip at `data/videos/sample.mp4` or update `DEFAULT_VIDEO_SOURCE` in `backend/.env`.

3. **Run the backend**
   ```bash
   cd backend
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

4. **Run the frontend**
   ```bash
   cd frontend
   npm install
   npm start
   ```

5. **Stream detections**
   - Open the frontend (default `http://localhost:3000`).
   - Click **Start Detection** to trigger the WebSocket pipeline.

## Docker Deployment
Launch the entire stack (backend, frontend, PostgreSQL, Redis, Nginx) with:
```bash
docker-compose up --build
```
Nginx will expose the unified UI at `http://localhost` and proxy `/ws` to the backend WebSocket.

## Testing
Use the enhanced smoke test script to validate configuration, database connectivity, and video IO:
```bash
python test_system_enhanced.py
```

## Configuration
All runtime options are managed through `backend/.env` and surfaced via `app.utils.config.Config`. Important keys include:
- `MODEL_PATH` - YOLO weights.
- `DEFAULT_VIDEO_SOURCE` - default video file/stream used by the backend.
- `DATABASE_URL` / `REDIS_URL` - external services for persistence and caching.
- `CONFIDENCE_THRESHOLD` / `IOU_THRESHOLD` - default detection thresholds.

Update the `.env` file or supply environment variables before starting the services.
