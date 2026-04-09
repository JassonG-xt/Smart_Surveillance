import React from 'react';
import { Progress } from 'antd';

function StatisticsPanel({ statistics }) {
  const { classDistribution } = statistics;
  const totalObjects = Object.values(classDistribution).reduce((sum, value) => sum + value, 0);

  if (!totalObjects) {
    return <div>No detections yet.</div>;
  }

  return (
    <div>
      {Object.entries(classDistribution).map(([label, count]) => {
        const percent = totalObjects ? (count / totalObjects) * 100 : 0;
        return (
          <div key={label} style={{ marginBottom: 16 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <strong>{label}</strong>
              <span>{count}</span>
            </div>
            <Progress percent={percent} showInfo={false} />
          </div>
        );
      })}
    </div>
  );
}

export default StatisticsPanel;
