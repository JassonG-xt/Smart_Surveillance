#!/usr/bin/env python3
"""
智能监控系统测试脚本
"""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
sys.path.append(str(ROOT_DIR / 'backend'))

from app.utils import get_config  # noqa: E402

def test_imports():
    """测试所有依赖包是否能正常导入"""
    print("🔍 测试依赖包导入...")
    
    try:
        import ultralytics
        print("✅ ultralytics 导入成功")
    except ImportError as e:
        print(f"❌ ultralytics 导入失败: {e}")
        return False
    
    try:
        import cv2
        print("✅ opencv-python 导入成功")
    except ImportError as e:
        print(f"❌ opencv-python 导入失败: {e}")
        return False
    
    try:
        import fastapi
        print("✅ fastapi 导入成功")
    except ImportError as e:
        print(f"❌ fastapi 导入失败: {e}")
        return False
    
    try:
        import uvicorn
        print("✅ uvicorn 导入成功")
    except ImportError as e:
        print(f"❌ uvicorn 导入失败: {e}")
        return False
    
    try:
        import numpy as np
        print("✅ numpy 导入成功")
    except ImportError as e:
        print(f"❌ numpy 导入失败: {e}")
        return False
    
    try:
        import torch
        print("✅ torch 导入成功")
    except ImportError as e:
        print(f"❌ torch 导入失败: {e}")
        return False
    
    return True

def test_yolo_model():
    """测试YOLO模型加载"""
    print("\n🤖 测试YOLO模型加载...")
    
    try:
        from ultralytics import YOLO
        model_path = ROOT_DIR / "yolov8n.pt"
        model = YOLO(str(model_path))
        print("✅ YOLOv8模型加载成功")
        
        # 测试模型推理
        import numpy as np
        test_image = np.random.randint(0, 255, (640, 640, 3), dtype=np.uint8)
        results = model(test_image)
        print("✅ YOLOv8模型推理测试成功")
        return True
    except Exception as e:
        print(f"❌ YOLO模型测试失败: {e}")
        return False

def test_detection_service():
    """测试检测服务"""
    print("\n🔍 测试检测服务...")
    
    try:
        from app.detection_service import DetectionService
        config = get_config()
        service = DetectionService(
            model_path=config.MODEL_PATH,
            default_conf=config.CONFIDENCE_THRESHOLD,
            default_iou=config.IOU_THRESHOLD,
        )
        print("✅ DetectionService 创建成功")
        
        # 测试检测功能
        import numpy as np
        test_frame = np.random.randint(0, 255, (640, 640, 3), dtype=np.uint8)
        result = service.detect_objects(test_frame)
        print("✅ 目标检测功能测试成功")
        return True
    except Exception as e:
        print(f"❌ 检测服务测试失败: {e}")
        return False

def test_fastapi():
    """测试FastAPI应用"""
    print("\n🌐 测试FastAPI应用...")
    
    try:
        from app.main import app
        print("✅ FastAPI应用创建成功")
        return True
    except Exception as e:
        print(f"❌ FastAPI应用测试失败: {e}")
        return False

def main():
    """主测试函数"""
    print("🚀 智能监控系统测试开始\n")
    
    # 测试依赖包
    if not test_imports():
        print("\n❌ 依赖包测试失败，请检查安装")
        return False
    
    # 测试YOLO模型
    if not test_yolo_model():
        print("\n❌ YOLO模型测试失败")
        return False
    
    # 测试检测服务
    if not test_detection_service():
        print("\n❌ 检测服务测试失败")
        return False
    
    # 测试FastAPI
    if not test_fastapi():
        print("\n❌ FastAPI应用测试失败")
        return False
    
    print("\n🎉 所有测试通过！系统可以正常使用")
    print("\n📋 下一步操作：")
    print("1. 启动后端服务: cd smart_surveillance_system/backend && python app/main.py")
    print("2. 访问API文档: http://localhost:8000/docs")
    print("3. 测试API: http://localhost:8000")
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)








