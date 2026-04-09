import React from 'react';
import { Form, InputNumber } from 'antd';

function SettingsPanel({ settings, onChange }) {
  const handleConfidenceChange = (value) => {
    onChange({ ...settings, confidence: value });
  };

  const handleIouChange = (value) => {
    onChange({ ...settings, iou: value });
  };

  return (
    <Form layout="vertical">
      <Form.Item label="Confidence threshold">
        <InputNumber
          min={0}
          max={1}
          step={0.05}
          value={settings.confidence}
          onChange={handleConfidenceChange}
          style={{ width: '100%' }}
        />
      </Form.Item>
      <Form.Item label="IoU threshold">
        <InputNumber
          min={0}
          max={1}
          step={0.05}
          value={settings.iou}
          onChange={handleIouChange}
          style={{ width: '100%' }}
        />
      </Form.Item>
    </Form>
  );
}

export default SettingsPanel;
