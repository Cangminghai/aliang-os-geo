import { Activity, CheckCircle2, CircleDashed } from 'lucide-react';
import type { FC } from 'react';
import type { TaskStateEvent } from '../types';
import { EmptyState, LoadingLine, Panel, Status } from './Ui';

const eventLabel = (event: TaskStateEvent) => {
  const entity = event.entity_type || '任务';
  const from = event.from_status || '未开始';
  const to = event.to_status || '已更新';
  return `${entity}：${from} → ${to}`;
};

const TaskTimeline: FC<{ events: TaskStateEvent[]; loading?: boolean }> = ({ events, loading = false }) => (
  <Panel title="任务时间线" eyebrow="ACTIVITY">
    {loading ? <LoadingLine label="正在读取任务事件" /> : events.length === 0 ? <EmptyState icon={<Activity size={20} />} title="尚无任务事件" body="运行流水线、质检、发布或检测后，状态变化会出现在这里。" /> : <div className="geo-timeline">
      {events.map((event, index) => <div className="geo-timeline-item" key={event.event_id || `${event.entity_id}-${index}`}>
        <div className="geo-timeline-marker">{event.to_status && /完成|发布|通过|成功|已收录/.test(event.to_status) ? <CheckCircle2 size={15} /> : <CircleDashed size={15} />}</div>
        <div className="geo-timeline-content"><strong>{eventLabel(event)}</strong><div><Status value={event.to_status} /><span>{event.created_at || '时间未知'}</span></div>{event.entity_id && <small>{event.entity_id}</small>}</div>
      </div>)}
    </div>}
  </Panel>
);

export default TaskTimeline;
