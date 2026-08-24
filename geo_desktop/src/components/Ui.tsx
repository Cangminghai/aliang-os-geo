import type { ButtonHTMLAttributes, FC, ReactNode } from 'react';
import { Badge, Modal } from '@mantine/core';
import { AlertTriangle, CheckCircle2, Info, LoaderCircle, Plus, RefreshCw, XCircle } from 'lucide-react';

export const Button: FC<ButtonHTMLAttributes<HTMLButtonElement> & { tone?: 'primary' | 'quiet' | 'danger' }> = ({ tone = 'quiet', className = '', children, ...props }) => (
  <button className={`geo-button geo-button-${tone} ${className}`} {...props}>{children}</button>
);

export const IconButton: FC<ButtonHTMLAttributes<HTMLButtonElement> & { label: string }> = ({ label, className = '', children, ...props }) => (
  <button className={`geo-icon-button ${className}`} aria-label={label} title={label} {...props}>{children}</button>
);

export const Status: FC<{ value?: string | boolean | null; children?: ReactNode }> = ({ value, children }) => {
  const text = children ?? (typeof value === 'boolean' ? (value ? '正常' : '待处理') : value || '未开始');
  const raw = String(text);
  const tone = /无未|无错误|无需|未发现/i.test(raw) || /通过|正常|已交付|已发布|可访问|达标|启用|成功|已配置|完成/i.test(raw) ? 'good' : /失败|错误|阻断|禁用|异常|断链/i.test(raw) ? 'bad' : /进行|待|低|警告|补发/i.test(raw) ? 'warn' : 'neutral';
  const color = tone === 'good' ? 'green' : tone === 'bad' ? 'red' : tone === 'warn' ? 'yellow' : 'gray';
  return <Badge className={`geo-status geo-status-${tone}`} color={color} variant="light" radius="sm" leftSection={<span className="geo-status-dot" />}>{text}</Badge>;
};

export const LoadingLine: FC<{ label?: string }> = ({ label = '正在读取数据' }) => <div className="geo-loading"><LoaderCircle size={16} className="geo-spin" />{label}</div>;

export const EmptyState: FC<{ icon?: ReactNode; title: string; body: string; action?: ReactNode }> = ({ icon = <Info size={22} />, title, body, action }) => (
  <div className="geo-empty"><div className="geo-empty-icon">{icon}</div><strong>{title}</strong><p>{body}</p>{action}</div>
);

export const ErrorBanner: FC<{ message?: string | null; onRetry?: () => void; onClose?: () => void }> = ({ message, onRetry, onClose }) => !message ? null : (
  <div className="geo-error-banner"><AlertTriangle size={17} /><span>{message}</span><span className="geo-spacer" />{onRetry && <Button onClick={onRetry}><RefreshCw size={14} />重试</Button>}{onClose && <IconButton label="关闭" onClick={onClose}>×</IconButton>}</div>
);

export const ConfirmDialog: FC<{
  title: string;
  body: string;
  confirmLabel?: string;
  tone?: 'primary' | 'danger';
  onConfirm: () => void;
  onCancel: () => void;
}> = ({ title, body, confirmLabel = '确认', tone = 'primary', onConfirm, onCancel }) => (
  <Modal
    opened
    onClose={onCancel}
    centered
    size="md"
    title={<div className="geo-mantine-modal-title"><span className="geo-eyebrow">请确认</span><strong>{title}</strong></div>}
    classNames={{ content: 'geo-mantine-modal', header: 'geo-mantine-modal-header', title: 'geo-mantine-modal-title-wrap', body: 'geo-mantine-modal-body' }}
  >
    <p className="geo-confirm-body">{body}</p>
    <div className="geo-modal-actions"><Button onClick={onCancel}>取消</Button><Button tone={tone} onClick={onConfirm}>{confirmLabel}</Button></div>
  </Modal>
);

export const Panel: FC<{ title: string; eyebrow?: string; action?: ReactNode; children: ReactNode; className?: string }> = ({ title, eyebrow, action, children, className = '' }) => (
  <section className={`geo-panel ${className}`}><div className="geo-panel-head"><div>{eyebrow && <span className="geo-eyebrow">{eyebrow}</span>}<h2>{title}</h2></div>{action}</div>{children}</section>
);

export const Metric: FC<{ label: string; value: ReactNode; detail?: string; tone?: 'good' | 'warn' | 'bad' | 'blue' }> = ({ label, value, detail, tone = 'blue' }) => (
  <div className="geo-metric"><span className="geo-metric-label">{label}</span><strong className={`geo-metric-value geo-metric-${tone}`}>{value}</strong>{detail && <span className="geo-metric-detail">{detail}</span>}</div>
);

export const ActionIcon: FC<{ kind: 'add' | 'ok' | 'bad' }> = ({ kind }) => kind === 'add' ? <Plus size={15} /> : kind === 'ok' ? <CheckCircle2 size={15} /> : <XCircle size={15} />;

export const PageHeader: FC<{ title: string; description?: string; action?: ReactNode; className?: string }> = ({ title, description, action, className = '' }) => (
  <header className={`geo-page-header ${className}`}>
    <div className="geo-page-header-copy">
      <h1>{title}</h1>
      {description && <p>{description}</p>}
    </div>
    {action}
  </header>
);
