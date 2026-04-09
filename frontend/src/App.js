import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Layout, Card, Row, Col, Statistic, Button, message } from 'antd';
import { PlayCircleOutlined, PauseCircleOutlined, SettingOutlined } from '@ant-design/icons';
import DetectionPanel from './components/DetectionPanel';
import StatisticsPanel from './components/StatisticsPanel';
import SettingsPanel from './components/SettingsPanel';
import './App.css';

const { Header, Content, Sider } = Layout;

const createInitialStats = () => ({
  totalFrames: 0,
  totalObjects: 0,
  averageObjects: 0,
  classDistribution: {},
});

const resolveWebSocketUrl = () => {
  const override = process.env.REACT_APP_WS_URL;
  if (override) return override;

  if (typeof window !== 'undefined') {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const { host, port } = window.location;
    // 开发环境（React Dev Server，端口 3000）默认直连后端 8000
    if (port === '3000') {
      return 'ws://localhost:8000/ws';
    }
    // 生产/经 Nginx 访问，走同源 /ws 由反代转发
    return `${protocol}//${host}/ws`;
  }

  return 'ws://localhost:8000/ws';
};

const resolveStreamUrl = () => {
  const override = process.env.REACT_APP_STREAM_URL;
  if (override) return override;

  if (typeof window !== 'undefined') {
    const { protocol, host, port } = window.location;
    // 开发环境默认直连后端 8000
    if (port === '3000') {
      return 'http://localhost:8000/stream';
    }
    // 生产/经 Nginx 访问，走同源 /stream 由反代转发
    return `${protocol}//${host}/stream`;
  }

  return 'http://localhost:8000/stream';
};

function App() {
  const [isDetecting, setIsDetecting] = useState(false);
  const [detectionData, setDetectionData] = useState(null);
  const [statistics, setStatistics] = useState(() => createInitialStats());
  const [settingsVisible, setSettingsVisible] = useState(false);
  const [settings, setSettings] = useState({
    confidence: 0.5,
    iou: 0.45,
  });
  const [streamUrl] = useState(() => resolveStreamUrl());

  const websocketRef = useRef(null);

  const apiStatistics = useMemo(
    () => ({
      totalFrames: statistics.totalFrames,
      totalObjects: statistics.totalObjects,
      averageObjects: Number(statistics.averageObjects.toFixed(2)),
      classDistribution: statistics.classDistribution,
    }),
    [statistics],
  );

  useEffect(() => {
    // Establish the WebSocket connection once the component mounts.
    const socket = new WebSocket(resolveWebSocketUrl());
    websocketRef.current = socket;

    socket.onopen = () => {
      message.success('Connected to detection service');
    };

    socket.onmessage = (event) => {
      const payload = JSON.parse(event.data);

      switch (payload.type) {
        case 'detection_started':
          message.success('Detection started');
          setIsDetecting(true);
          break;
        case 'detection_result':
          setDetectionData(payload);
          updateStatistics(payload);
          break;
        case 'detection_reset':
          setStatistics(createInitialStats());
          setDetectionData(null);
          message.info('Video restarted, statistics cleared');
          break;
        case 'detection_stopped':
          message.info('Detection stopped');
          setIsDetecting(false);
          break;
        case 'info':
          message.info(payload.message);
          break;
        case 'error':
          message.error(payload.message);
          break;
        default:
          console.warn('Unknown message', payload);
      }
    };

    socket.onclose = () => {
      setIsDetecting(false);
      message.info('WebSocket connection closed');
    };

    socket.onerror = () => {
      message.error('WebSocket connection error');
    };

    return () => {
      socket.close(1000);
    };
  }, []);

  const updateStatistics = (data) => {
    setStatistics((prev) => {
      const frameDetections = data.detections ?? [];
      const frameDistribution = frameDetections.reduce((acc, det) => {
        const key = det.class_name ?? det.class;
        if (key) {
          acc[key] = (acc[key] || 0) + 1;
        }
        return acc;
      }, {});
      const frameTotal = typeof data.total_objects === 'number' ? data.total_objects : frameDetections.length;

      const nextTotalFrames = prev.totalFrames + 1;
      const nextTotalObjects = prev.totalObjects + frameTotal;

      return {
        totalFrames: nextTotalFrames,
        totalObjects: nextTotalObjects,
        averageObjects: nextTotalFrames ? nextTotalObjects / nextTotalFrames : 0,
        classDistribution: frameDistribution,
      };
    });
  };

  const sendMessage = (payload) => {
    if (!websocketRef.current || websocketRef.current.readyState !== WebSocket.OPEN) {
      message.error('WebSocket is not ready');
      return false;
    }
    websocketRef.current.send(JSON.stringify(payload));
    return true;
  };

  const handleStartDetection = () => {
    const sent = sendMessage({ type: 'start_detection', ...settings });
    if (!sent) {
      return;
    }
    setDetectionData(null);
    setStatistics(createInitialStats());
  };

  const handleStopDetection = () => {
    sendMessage({ type: 'stop_detection' });
  };

  const handleSettingsChange = (updatedSettings) => {
    setSettings(updatedSettings);
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header className="app-header">
        <h1 className="app-title">Smart Surveillance System</h1>
        <div className="app-controls">
          <Button
            type={isDetecting ? 'default' : 'primary'}
            icon={isDetecting ? <PauseCircleOutlined /> : <PlayCircleOutlined />}
            danger={isDetecting}
            onClick={isDetecting ? handleStopDetection : handleStartDetection}
          >
            {isDetecting ? 'Stop Detection' : 'Start Detection'}
          </Button>
          <Button
            icon={<SettingOutlined />}
            onClick={() => setSettingsVisible(!settingsVisible)}
            style={{ marginLeft: 12 }}
          >
            Settings
          </Button>
        </div>
      </Header>

      <Layout>
        <Sider width={320} className="app-sider">
          <Card title="System Statistics" variant="borderless" className="app-card">
            <Row gutter={[16, 16]}>
              <Col span={12}>
                <Statistic title="Frames" value={apiStatistics.totalFrames} />
              </Col>
              <Col span={12}>
                <Statistic title="Detections" value={apiStatistics.totalObjects} />
              </Col>
              <Col span={24}>
                <Statistic title="Average Objects" value={apiStatistics.averageObjects} />
              </Col>
            </Row>
          </Card>

          <Card title="Class Distribution" variant="borderless" className="app-card">
            <StatisticsPanel statistics={apiStatistics} />
          </Card>

          {settingsVisible && (
            <Card title="Detection Settings" variant="borderless" className="app-card">
              <SettingsPanel settings={settings} onChange={handleSettingsChange} />
            </Card>
          )}
        </Sider>

        <Content className="app-content">
          <DetectionPanel detectionData={detectionData} isDetecting={isDetecting} streamUrl={streamUrl} />
        </Content>
      </Layout>
    </Layout>
  );
}

export default App;
