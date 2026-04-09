# 智能监控系统 - 增强版

## 新增功能

### 1. 数据目录结构
```
smart_surveillance_system/
├── data/
│   ├── datasets/          # 数据集存储
│   ├── videos/            # 测试视频存储
│   └── logs/              # 日志文件
├── backend/
│   ├── app/
│   │   ├── models/        # 数据库模型
│   │   ├── utils/         # 工具函数
│   │   └── .env          # 环境配置
```

### 2. 数据库支持
- **PostgreSQL**: 主数据库，存储检测记录和事件
- **Redis**: 缓存和会话存储
- **SQLAlchemy**: ORM框架，支持数据模型管理

#### 数据模型
- `DetectionRecord`: 检测记录表
  - 存储每帧的检测结果
  - 包含边界框、置信度、类别等信息
  - 支持报警标记和元数据

- `DetectionEvent`: 检测事件表
  - 存储重要事件（报警、警告等）
  - 支持事件状态管理
  - 关联检测记录

### 3. 配置管理
- **环境变量**: 通过 `.env` 文件统一管理配置
- **配置类**: `Config` 类提供类型安全的配置访问
- **Docker支持**: 容器化部署时自动加载环境变量

#### 主要配置项
```env
# 数据库配置
DATABASE_URL=postgresql://postgres:password@db:5432/surveillance
REDIS_URL=redis://redis:6379

# 模型配置
MODEL_PATH=../yolov8n.pt
CONFIDENCE_THRESHOLD=0.5
IOU_THRESHOLD=0.45

# 视频处理配置
DEFAULT_FPS=30
MAX_FRAME_SIZE=1920x1080
DETECTION_CLASSES=person,car,truck,bus,motorcycle,bicycle
```

### 4. 视频处理工具
- **VideoReader**: 支持多种视频源
  - 本地视频文件
  - RTSP流
  - 摄像头输入
  - 自动帧率控制
  - 异步读取

- **VideoWriter**: 视频输出
  - 支持多种编码格式
  - 自动帧率设置

- **FrameRateController**: 帧率控制
  - 精确的帧率控制
  - 性能优化

### 5. 日志系统
- **Loguru**: 现代化日志库
- **多级别日志**: DEBUG, INFO, WARNING, ERROR
- **文件轮转**: 自动日志文件管理
- **彩色输出**: 控制台彩色日志

## 快速开始

### 1. 环境准备
```bash
# 安装依赖
cd smart_surveillance_system/backend
pip install -r requirements.txt

# 设置环境变量
cp .env.example .env  # 编辑配置
```

### 2. 数据库初始化
```bash
# 启动数据库服务
docker-compose up db redis -d

# 初始化数据库表
python -m app.init_db
```

### 3. 系统测试
```bash
# 运行增强版测试
python test_system_enhanced.py
```

### 4. 启动完整系统
```bash
# 启动所有服务
docker-compose up

# 访问应用
# 前端: http://localhost:3000
# 后端API: http://localhost:8000
# 数据库: localhost:5432
# Redis: localhost:6379
```

## API 接口

### 健康检查
```http
GET /health
```
返回系统状态和配置信息

### WebSocket 连接
```http
WS /ws
```
实时视频流和检测结果推送

## 开发指南

### 添加新的检测类别
1. 修改 `.env` 文件中的 `DETECTION_CLASSES`
2. 重启应用

### 自定义视频处理
```python
from app.utils import VideoReader, FrameRateController

# 创建视频读取器
with VideoReader("path/to/video.mp4", fps=30) as reader:
    controller = FrameRateController(30)
    
    while True:
        if controller.should_process_frame():
            frame = reader.read_frame()
            if frame is not None:
                # 处理帧
                process_frame(frame)
```

### 数据库操作
```python
from app.models import get_db, DetectionRecord
from sqlalchemy.orm import Session

def create_detection_record(db: Session, **kwargs):
    record = DetectionRecord(**kwargs)
    db.add(record)
    db.commit()
    return record
```

## 部署说明

### Docker 部署
```bash
# 构建镜像
docker-compose build

# 启动服务
docker-compose up -d

# 查看日志
docker-compose logs -f
```

### 生产环境配置
1. 修改 `.env` 文件中的敏感信息
2. 设置强密码和密钥
3. 配置SSL证书
4. 设置日志级别为 `INFO` 或 `WARNING`

## 故障排除

### 常见问题
1. **数据库连接失败**: 检查 `DATABASE_URL` 配置
2. **模型加载失败**: 确认模型文件路径正确
3. **视频读取失败**: 检查视频文件格式和路径
4. **内存不足**: 调整 `VIDEO_BUFFER_SIZE` 和 `MAX_FRAME_SIZE`

### 日志查看
```bash
# 查看应用日志
tail -f data/logs/app.log

# 查看Docker日志
docker-compose logs backend
```

## 下一步计划

1. **实时检测**: 集成YOLO模型进行实时目标检测
2. **报警系统**: 实现智能报警和通知
3. **用户界面**: 完善前端监控界面
4. **性能优化**: 多线程处理和GPU加速
5. **数据可视化**: 检测统计和趋势分析
