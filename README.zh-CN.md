# 智能监控系统（中文文档）

一个基于 YOLOv8、FastAPI 与 React 构建的端到端视频监控原型。项目提供实时推理后端与仪表盘式前端，用于展示检测结果、统计信息以及异常告警。

## 项目结构
```
smart_surveillance_system/
|-- backend/                # FastAPI 应用、模型推理与持久化
|   |-- app/
|   |   |-- detection_service.py
|   |   |-- main.py
|   |   |-- databasemodels/
|   |   \-- utils/
|   |-- Dockerfile
|   \-- requirements.txt
|-- frontend/               # React 单页前端
|   |-- src/
|   |   |-- App.js
|   |   \-- components/
|   |-- Dockerfile
|   \-- package.json
|-- data/                   # 挂载数据目录（视频/模型/日志）
|-- docker-compose.yml      # 本地编排
|-- nginx.conf              # 统一部署的反向代理配置
|-- test_system.py          # 经典冒烟测试脚本
\-- test_system_enhanced.py # 后端综合冒烟测试
```

## 核心特性
- YOLOv8 与 OpenCV 构建的实时检测流水线。
- WebSocket 推送标注图像、元数据与异常提示。
- 基于 FastAPI、PostgreSQL、SQLAlchemy 的后端存储。
- React 仪表盘展示实时画面、统计图表与阈值配置。
- Docker Compose 集成后端、前端、PostgreSQL、Redis 与 Nginx。

## 快速开始
1. **安装依赖**
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. **准备模型与示例视频**
   - 将 YOLO 权重文件放置在项目根目录（默认路径为 `smart_surveillance_system/yolov8n.pt`）。
   - 在 `data/videos/sample.mp4` 放置测试视频，或修改 `backend/.env` 中的 `DEFAULT_VIDEO_SOURCE`。

3. **启动后端服务**
   ```bash
   cd backend
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   - 启动完成后访问 `http://localhost:8000/health`，确认返回状态为 healthy。

4. **启动前端服务**
   ```bash
   cd frontend
   npm install
   npm start
   ```

5. **配置前端 WebSocket 目标**
   - 在 `frontend` 目录创建（或编辑） `.env.local` 文件，并写入<br>`REACT_APP_WS_URL=ws://localhost:8000/ws`，确保前端直连 FastAPI WebSocket。
   - 若通过命令行临时运行，可先执行 `set REACT_APP_WS_URL=ws://localhost:8000/ws` 再启动 `npm start`。

6. **体验实时检测**
   - 访问前端（默认地址 `http://localhost:3000`）。
   - 点击 **Start Detection** 按钮，与后端建立 WebSocket 连接获取检测流。
   - 默认 `.env` 中开启了 `LOOP_VIDEO_SOURCE=True`，本地示例视频会循环播放；如需单次播放可改为 `False`。

## Docker 部署
使用 Docker Compose 一键启动整套环境（后端、前端、PostgreSQL、Redis、Nginx）：
```bash
docker-compose up --build
```
Nginx 将在 `http://localhost` 暴露统一入口，并代理 `/ws` 到后端 WebSocket。

## 测试
使用增强版冒烟测试脚本验证配置、数据库连通性与视频读写：
```bash
python test_system_enhanced.py
```

## 配置说明
运行时配置集中在 `backend/.env` 并由 `app.utils.config.Config` 管理。关键变量包括：
- `MODEL_PATH`：YOLO 权重文件位置。
- `DEFAULT_VIDEO_SOURCE`：默认视频源。
- `DATABASE_URL` / `REDIS_URL`：数据库与缓存连接。
- `CONFIDENCE_THRESHOLD` / `IOU_THRESHOLD`：检测阈值。

启动服务前请根据环境需求修改 `.env` 或设置对应的环境变量。

## 维护与建议
- 推理性能依赖 GPU/CPU 能力，必要时调整 `DEFAULT_FPS` 与帧尺寸。
- 长时间运行建议启用持久化日志与数据库备份。
- 前端可结合企业配色与权限体系继续深化。

## 许可证
项目仅用于学习与研究用途，实际商用部署前请确保遵循相关许可与法律要求。
