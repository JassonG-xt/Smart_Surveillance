# Smart Surveillance Remediation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the current smart surveillance demo reliably runnable, behaviorally correct, and maintainable enough for continued iteration.

**Architecture:** Fix the system in three passes: first restore the broken delivery path and runtime prerequisites, then eliminate correctness issues in the detection/streaming flow, then tighten engineering quality with real tests and doc cleanup. Avoid feature expansion until these core gaps are closed.

**Tech Stack:** Python, FastAPI, SQLAlchemy, OpenCV, Ultralytics YOLO, React, Ant Design, Docker Compose, Nginx

---

## File Map

- Modify: `backend/app/main.py`
- Modify: `backend/app/detection_service.py`
- Modify: `backend/app/utils/config.py`
- Modify: `frontend/src/App.js`
- Modify: `frontend/src/components/DetectionPanel.js`
- Modify: `frontend/Dockerfile`
- Modify: `docker-compose.yml`
- Modify: `README.md`
- Modify: `README.zh-CN.md`
- Modify: `test_system_enhanced.py`
- Modify: `test_system.py`
- Create: `frontend/nginx.conf` or remove the broken copy step from `frontend/Dockerfile`
- Create: `backend/tests/test_detection_flow.py`
- Create: `frontend/src/App.test.js`

### Task 1: Restore the deployment path

**Files:**
- Modify: `frontend/Dockerfile`
- Create: `frontend/nginx.conf` or reuse repo-root config deliberately
- Modify: `docker-compose.yml`
- Test: build commands for frontend and compose config validation

- [ ] **Step 1: Make the frontend image self-contained**

Choose one of these two implementations and delete the other:

```dockerfile
# Option A: keep nginx in the frontend image
FROM node:18-alpine as build
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/build /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

```nginx
server {
    listen 80;
    server_name _;

    root /usr/share/nginx/html;
    index index.html;

    location / {
        try_files $uri /index.html;
    }
}
```

- [ ] **Step 2: Validate the frontend image path**

Run: `docker build -f frontend/Dockerfile frontend`
Expected: build completes without `COPY nginx.conf` errors

- [ ] **Step 3: Align compose ports and intent**

If the frontend container uses Nginx, use container port `80`, not `3000`:

```yaml
frontend:
  build: ./frontend
  ports:
    - "3000:80"
```

- [ ] **Step 4: Validate compose parsing**

Run: `docker compose config`
Expected: merged config renders successfully with no missing file errors

- [ ] **Step 5: Commit**

```bash
git add frontend/Dockerfile frontend/nginx.conf docker-compose.yml
git commit -m "fix: repair frontend container deployment path"
```

### Task 2: Make runtime prerequisites honest and reproducible

**Files:**
- Modify: `README.md`
- Modify: `README.zh-CN.md`
- Modify: `test_system_enhanced.py`
- Test: `python3 test_system_enhanced.py`

- [ ] **Step 1: Update docs to match the actual environment requirements**

Document these exact prerequisites:

```text
1. Install backend dependencies from backend/requirements.txt before running backend tests.
2. Provide a YOLO weight file such as yolov8n.pt at the project root.
3. Start PostgreSQL before running database smoke tests.
4. Frontend production build works, but Docker deployment depends on the frontend image fix.
```

- [ ] **Step 2: Split smoke-test failure modes clearly**

Adjust `test_system_enhanced.py` so missing optional runtime prerequisites print explicit skip-style messages instead of failing at import time. Guard imports or print a clear message before deeper checks:

```python
try:
    from app.init_db import init_database
except ModuleNotFoundError as exc:
    print(f"Backend dependencies missing: {exc}. Run: pip install -r backend/requirements.txt")
    raise
```

- [ ] **Step 3: Run the enhanced smoke test in a prepared environment**

Run: `python3 test_system_enhanced.py`
Expected: either passes prerequisite checks or prints explicit actionable failures instead of ambiguous crashes

- [ ] **Step 4: Commit**

```bash
git add README.md README.zh-CN.md test_system_enhanced.py
git commit -m "docs: align setup instructions with actual runtime requirements"
```

### Task 3: Fix detection and stream correctness

**Files:**
- Modify: `backend/app/main.py`
- Modify: `frontend/src/components/DetectionPanel.js`
- Test: manual end-to-end detection session

- [ ] **Step 1: Decide on one visual source of truth**

Use one of these approaches:

```text
Option A: send annotated JPEG frames over WebSocket and display exactly those frames
Option B: keep MJPEG stream, but include frame sequence IDs and only overlay detections that match the rendered frame
```

Prefer Option A for a demo system because it removes synchronization drift.

- [ ] **Step 2: Remove the current unsynchronized overlay design**

Current problem to eliminate:

```text
- /stream emits raw latest frames
- /ws emits detections from sampled frames
- frontend overlays detection boxes onto whichever MJPEG frame happens to be visible
```

- [ ] **Step 3: Implement the minimal synchronized transport**

If choosing annotated-frame transport, `run_detection_loop` should emit:

```python
detection_payload = {
    "type": "detection_result",
    "timestamp": detection_result["timestamp"],
    "frame_id": frame_index,
    "video_source": source,
    "detections": detection_result["detections"],
    "total_objects": detection_result["total_objects"],
    "anomalies": anomalies,
    "image_base64": encode_frame_to_base64(
        detection_service.draw_detections(frame_copy, detection_result["detections"])
    ),
}
```

- [ ] **Step 4: Render the synchronized frame directly in the frontend**

Use the payload image:

```jsx
const imageSrc = detectionData?.image_base64
  ? `data:image/jpeg;base64,${detectionData.image_base64}`
  : null;
```

Then remove the canvas overlay logic entirely if the backend sends pre-annotated images.

- [ ] **Step 5: Verify behavior manually**

Run:
```bash
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000
cd frontend && npm start
```

Expected:
- boxes stay visually aligned with the displayed frame
- stopping and restarting detection does not leave stale boxes on screen

- [ ] **Step 6: Commit**

```bash
git add backend/app/main.py frontend/src/components/DetectionPanel.js
git commit -m "fix: synchronize displayed frames with detection results"
```

### Task 4: Reclaim capture resources correctly

**Files:**
- Modify: `backend/app/main.py`
- Test: repeated start/stop sessions

- [ ] **Step 1: Add source-level reference tracking**

Maintain a per-source session count:

```python
_source_session_counts: Dict[str, int] = {}
```

- [ ] **Step 2: Increment when a detection session starts and decrement on stop**

When a session starts:

```python
_source_session_counts[source] = _source_session_counts.get(source, 0) + 1
```

When a session stops:

```python
remaining = max(0, _source_session_counts.get(source, 0) - 1)
if remaining == 0:
    _source_session_counts.pop(source, None)
    _capture_running[source] = False
    reader = _capture_readers.pop(source, None)
    if reader:
        reader.stop()
    _capture_threads.pop(source, None)
    _latest_frames.pop(source, None)
    _latest_frame_locks.pop(source, None)
else:
    _source_session_counts[source] = remaining
```

- [ ] **Step 3: Verify repeated start/stop does not leak work**

Manual test:
1. Start detection
2. Stop detection
3. Start detection again
4. Stop detection again

Expected:
- no duplicate capture loops for one source
- no stale frame reuse after stop
- no background-thread accumulation in logs

- [ ] **Step 4: Commit**

```bash
git add backend/app/main.py
git commit -m "fix: clean up capture resources when sessions end"
```

### Task 5: Remove dead configuration and wire real behavior

**Files:**
- Modify: `backend/app/detection_service.py`
- Modify: `backend/app/utils/config.py`
- Modify: `README.md`
- Modify: `README.zh-CN.md`
- Test: focused backend tests

- [ ] **Step 1: Enforce `DETECTION_CLASSES` during inference post-processing**

Filter detections after YOLO prediction:

```python
allowed = set(self.config.DETECTION_CLASSES)
if allowed and self.class_names[class_id] not in allowed:
    continue
```

- [ ] **Step 2: Honor `ALERT_ENABLED`**

Short-circuit anomaly generation:

```python
def detect_anomalies(self, detections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not self.config.ALERT_ENABLED:
        return []
    ...
```

- [ ] **Step 3: Update docs so exposed config matches actual behavior**

Document only settings that now truly affect the runtime.

- [ ] **Step 4: Run focused validation**

Run: `python3 -m pytest backend/tests/test_detection_flow.py -q`
Expected: class filtering and alert toggling tests pass

- [ ] **Step 5: Commit**

```bash
git add backend/app/detection_service.py backend/app/utils/config.py README.md README.zh-CN.md backend/tests/test_detection_flow.py
git commit -m "fix: connect detection and alert config to runtime behavior"
```

### Task 6: Fix frontend statistics semantics

**Files:**
- Modify: `frontend/src/App.js`
- Modify: `frontend/src/components/StatisticsPanel.js`
- Test: `frontend/src/App.test.js`

- [ ] **Step 1: Separate frame-local data from cumulative data**

Target shape:

```js
{
  totalFrames: 0,
  totalObjects: 0,
  averageObjects: 0,
  classDistribution: {}
}
```

But update `classDistribution` cumulatively:

```js
const nextDistribution = { ...prev.classDistribution };
Object.entries(frameDistribution).forEach(([key, count]) => {
  nextDistribution[key] = (nextDistribution[key] || 0) + count;
});
```

- [ ] **Step 2: Verify panel wording matches the data**

If the panel is cumulative, title it as cumulative. If it is current-frame only, reset it every frame and rename it accordingly. Prefer cumulative for this dashboard.

- [ ] **Step 3: Add a frontend test**

Example behavior to assert:

```jsx
// frame 1: person x2
// frame 2: car x1
// expected cumulative distribution: person=2, car=1
```

- [ ] **Step 4: Run the frontend test and build**

Run: `npm test -- --watchAll=false`
Expected: PASS

Run: `npm run build`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/App.js frontend/src/components/StatisticsPanel.js frontend/src/App.test.js
git commit -m "fix: make dashboard statistics cumulative and consistent"
```

### Task 7: Replace fake smoke tests with real path coverage

**Files:**
- Modify: `test_system.py`
- Modify: `test_system_enhanced.py`
- Create: `backend/tests/test_detection_flow.py`
- Test: pytest commands

- [ ] **Step 1: Stop treating print-only scripts as sufficient verification**

Keep smoke scripts if needed, but add real assertions for:

```text
- app startup with model path resolution
- detection payload schema
- anomaly toggle behavior
- persistence behavior on DB failure
```

- [ ] **Step 2: Add a focused backend pytest module**

Suggested tests:

```python
def test_detect_anomalies_returns_empty_when_alerts_disabled(): ...
def test_detection_classes_filter_excludes_unlisted_classes(): ...
def test_persist_detection_skips_empty_payload(): ...
```

- [ ] **Step 3: Run the new tests**

Run: `python3 -m pytest backend/tests/test_detection_flow.py -q`
Expected: PASS

- [ ] **Step 4: Keep smoke scripts honest**

Change wording from:

```text
"所有测试通过！系统可以正常使用"
```

to wording that reflects scope, for example:

```text
"基础冒烟检查通过；这不代表端到端检测链路已完全验证"
```

- [ ] **Step 5: Commit**

```bash
git add test_system.py test_system_enhanced.py backend/tests/test_detection_flow.py
git commit -m "test: replace optimistic smoke messaging with real backend checks"
```

### Task 8: Clean up docs and remove misleading claims

**Files:**
- Modify: `README.md`
- Modify: `README.zh-CN.md`
- Modify: `IMPLEMENTATION_SUMMARY.md`
- Modify: `开发计划.md`

- [ ] **Step 1: Re-state the project status honestly**

Use wording like:

```text
Current status: runnable prototype with YOLO detection, WebSocket updates, basic dashboard, and partial persistence. Deployment and automated verification are still being stabilized.
```

- [ ] **Step 2: Remove claims that are not currently true**

Specifically review and correct:
- fully working Docker stack
- comprehensive backend smoke tests
- production-grade anomaly alerts
- completed roadmap items that are still unchecked in the plan

- [ ] **Step 3: Add a short “known limitations” section**

Include:
- demo-oriented single-stream assumption
- local prerequisite sensitivity
- limited automated test coverage
- partial operational hardening

- [ ] **Step 4: Commit**

```bash
git add README.md README.zh-CN.md IMPLEMENTATION_SUMMARY.md 开发计划.md
git commit -m "docs: align project status and limitations with reality"
```

## Priority Order

1. Task 1: Restore the deployment path
2. Task 2: Make runtime prerequisites honest and reproducible
3. Task 3: Fix detection and stream correctness
4. Task 4: Reclaim capture resources correctly
5. Task 5: Remove dead configuration and wire real behavior
6. Task 6: Fix frontend statistics semantics
7. Task 7: Replace fake smoke tests with real path coverage
8. Task 8: Clean up docs and remove misleading claims

## Self-Review

- Coverage: deployment, prerequisites, runtime correctness, resource lifecycle, configuration, frontend correctness, testing, and docs are all covered.
- Placeholder scan: no `TODO` or deferred placeholders remain.
- Consistency: the plan assumes synchronized frame delivery, explicit config wiring, and pytest-based backend checks throughout.
