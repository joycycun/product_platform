export function resolveHandoff(data, rows) {
  const legacy =
    rows.find(
      (r) => r.id === data.prototype_id && r.kind === 'work_item' && r.data.kind === 'prototype_integration',
    )?.data || {};
  return {
    ...data,
    ...Object.fromEntries(
      ['software_version', 'hardware_version', 'structure_version', 'device_id', 'batch'].map((key) => [
        key,
        data[key] || legacy[key] || '',
      ]),
    ),
  };
}
export function HandoffDetails({ data }) {
  return (
    <div class="handoff-details">
      <p>
        交付版本：软件／固件 {data.software_version || '未填写'} · 硬件 {data.hardware_version || '未填写'} · 结构{' '}
        {data.structure_version || '未填写'}
      </p>
      {data.device_id && <p>设备编号：{data.device_id}</p>}
      {data.batch && <p>样机批次：{data.batch}</p>}
      {data.scope && <p>可测试功能范围：{data.scope}</p>}
      <p
        style={{
          whiteSpace: 'pre-wrap',
        }}
      >
        已知问题和注意事项：{data.known_issues || data.excluded_scope || '未填写'}
      </p>
      {data.id && <p>移交记录：{data.id}</p>}
    </div>
  );
}
