import React, { useEffect, useRef } from 'react';
import { Card, Empty, List, Tag, Typography } from 'antd';

const { Paragraph, Text } = Typography;

const panelStyle = {
  minHeight: 520,
  display: 'flex',
  flexDirection: 'column',
};

const frameContainerStyle = {
  flex: 1,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  background: '#101216',
  borderRadius: 8,
  marginBottom: 16,
  position: 'relative',
  overflow: 'hidden',
};

function DetectionPanel({ detectionData, isDetecting, streamUrl }) {
  const canvasRef = useRef(null);
  const imageRef = useRef(null);

  const detections = detectionData?.detections ?? [];
  const totalObjects = detectionData?.total_objects ?? 0;
  const anomalies = detectionData?.anomalies ?? [];
  const timestamp = detectionData?.timestamp;

  useEffect(() => {
    const canvas = canvasRef.current;
    const img = imageRef.current;
    if (!canvas || !img) {
      return;
    }

    const drawOverlay = () => {
      if (!img.naturalWidth || !img.naturalHeight) {
        return;
      }

      const rect = img.getBoundingClientRect();
      const width = rect.width || img.naturalWidth;
      const height = rect.height || img.naturalHeight;

      canvas.width = width;
      canvas.height = height;

      const ctx = canvas.getContext('2d');
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.font = '12px sans-serif';

      const scaleX = width / img.naturalWidth;
      const scaleY = height / img.naturalHeight;

      detections.forEach((det) => {
        const [x1, y1, x2, y2] = det.bbox || [];
        if (typeof x1 !== 'number' || typeof y1 !== 'number' || typeof x2 !== 'number' || typeof y2 !== 'number') {
          return;
        }

        const sx1 = x1 * scaleX;
        const sy1 = y1 * scaleY;
        const sx2 = x2 * scaleX;
        const sy2 = y2 * scaleY;

        ctx.strokeStyle = '#00ff88';
        ctx.lineWidth = 2;
        ctx.strokeRect(sx1, sy1, sx2 - sx1, sy2 - sy1);

        const label = `${det.class_name ?? 'object'}${det.track_id ? ` #${det.track_id}` : ''}`;
        const score = det.confidence ? ` ${(det.confidence * 100).toFixed(1)}%` : '';
        const text = `${label}${score}`;
        const padding = 4;
        const textWidth = ctx.measureText(text).width;
        const textHeight = 14;
        const rectX = sx1;
        const rectY = Math.max(0, sy1 - textHeight - padding);

        ctx.fillStyle = 'rgba(0, 0, 0, 0.6)';
        ctx.fillRect(rectX, rectY, textWidth + padding * 2, textHeight + padding);
        ctx.fillStyle = '#ffffff';
        ctx.fillText(text, rectX + padding, rectY + textHeight - 2);
      });
    };

    if (imageRef.current && imageRef.current.complete) {
      drawOverlay();
    } else if (imageRef.current) {
      imageRef.current.onload = drawOverlay;
    }

    return () => {
      if (imageRef.current) {
        imageRef.current.onload = null;
      }
    };
  }, [detections, streamUrl]);

  if (!isDetecting) {
    return (
      <Card title="Live Detection" style={panelStyle}>
        <Empty description="Start detection to see live results" />
      </Card>
    );
  }

  return (
    <Card title="Live Detection" style={panelStyle}>
      <div style={frameContainerStyle}>
        {streamUrl ? (
          <>
            <img
              ref={imageRef}
              src={streamUrl}
              alt="Live stream"
              style={{ maxHeight: '100%', maxWidth: '100%', borderRadius: 8, display: 'block' }}
            />
            <canvas
              ref={canvasRef}
              style={{
                position: 'absolute',
                top: 0,
                left: 0,
                pointerEvents: 'none',
              }}
            />
          </>
        ) : (
          <Empty description="Stream URL not configured" />
        )}
      </div>

      <Paragraph>
        <Text strong>Total objects:</Text> {totalObjects}
        <br />
        <Text strong>Timestamp:</Text> {timestamp ? new Date(timestamp).toLocaleString() : 'N/A'}
      </Paragraph>

      <List
        bordered
        header={<strong>Detections</strong>}
        dataSource={detections}
        renderItem={(item, index) => (
          <List.Item key={`${item.class_name}-${index}`}>
            <div style={{ width: '100%' }}>
              <div>
                <Text strong>{item.class_name}</Text>{' '}
                <Tag color="blue">{(item.confidence * 100).toFixed(1)}%</Tag>
              </div>
              <Text type="secondary">BBox: [{item.bbox.join(', ')}]</Text>
            </div>
          </List.Item>
        )}
      />

      {anomalies.length > 0 && (
        <List
          style={{ marginTop: 16 }}
          bordered
          header={<strong>Alerts</strong>}
          dataSource={anomalies}
          renderItem={(item, index) => (
            <List.Item key={`${item.type}-${index}`}>
              <div>
                <Text strong>{item.type}</Text>
                <br />
                <Text>{item.description}</Text>
              </div>
            </List.Item>
          )}
        />
      )}
    </Card>
  );
}

export default DetectionPanel;
