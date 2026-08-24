import { useMemo, useState, type FC } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, BarChart3, Building2, CircleAlert, FileCheck2, RefreshCw, ShieldCheck } from 'lucide-react';
import { useWorkspaceStore } from '../store/useWorkspaceStore';
import { Button, EmptyState, LoadingLine, Metric, PageHeader, Panel, Status } from '../components/Ui';

const pct = (value?: number) => value == null ? '—' : `${Math.round(value * 100)}%`;

const OverviewPage: FC = () => {
  const { companies, loading, taskErrors, systemStatus, loadOverview, resolveError, retryTaskError } = useWorkspaceStore();
  const [retryingError, setRetryingError] = useState<string | null>(null);
  const stats = useMemo(() => {
    const active = companies.filter((item) => !/已交付|完成/.test(String(item.delivery_status ?? ''))).length;
    const delivered = companies.filter((item) => /已交付|完成|达标/.test(String(item.delivery_status ?? ''))).length;
    const visibility = companies.filter((item) => item.overall_visibility != null).map((item) => Number(item.overall_visibility));
    const statuses = { active, delivered, waiting: Math.max(0, companies.length - active - delivered) };
    return { active, delivered, waiting: statuses.waiting, average: visibility.length ? visibility.reduce((a, b) => a + b, 0) / visibility.length : null };
  }, [companies]);

  if (loading) return <LoadingLine label="正在加载公司与系统状态" />;

  return <div className="geo-page">
    <PageHeader title="运营总览" description="集中查看公司曝光、交付状态和需要处理的运行问题。" action={<Button onClick={() => void loadOverview()}><RefreshCw size={15} />刷新</Button>} />
    <div className="geo-metric-grid"><Metric label="公司" value={companies.length} /><Metric label="进行中" value={stats.active} tone="warn" /><Metric label="已达标" value={stats.delivered} tone="good" /><Metric label="平均曝光" value={pct(stats.average ?? undefined)} tone="blue" /></div>

    {companies.length === 0 ? <EmptyState icon={<Building2 size={22} />} title="还没有公司" body="从公司页创建第一条公司档案。" action={<Link className="geo-button geo-button-primary" to="/companies">新增公司</Link>} /> : <>
      <div className="geo-grid-2 geo-overview-visuals"><Panel title="曝光概览" action={<BarChart3 size={17} className="geo-muted" />}><div className="geo-company-bars">{companies.slice(0, 7).map((item) => { const visibility = Math.max(0, Math.min(1, Number(item.overall_visibility ?? 0))); return <Link className="geo-company-bar" to={`/companies/${item.project_id}/strategy`} key={item.project_id}><div><strong>{item.company_name}</strong><span>{pct(item.overall_visibility)}</span></div><div className="geo-bar-track"><span style={{ width: `${visibility * 100}%` }} /></div></Link>; })}</div></Panel><Panel title="状态分布"><div className="geo-status-chart"><div className="geo-status-total"><strong>{companies.length}</strong><span>家公司</span></div><div className="geo-status-bars"><div><span><i className="geo-dot geo-dot-good" />已达标</span><strong>{stats.delivered}</strong></div><div><span><i className="geo-dot geo-dot-warn" />进行中</span><strong>{stats.active}</strong></div><div><span><i className="geo-dot geo-dot-neutral" />待处理</span><strong>{stats.waiting}</strong></div></div></div></Panel></div>
      <div className="geo-grid-2">
      <Panel title="公司交付池" eyebrow="COMPANIES" action={<Link className="geo-inline-link" to="/companies">查看全部 <ArrowRight size={14} /></Link>}>
        <div className="geo-table-wrap"><table className="geo-table"><thead><tr><th>公司 / 品牌</th><th>状态</th><th>曝光</th><th>下一动作</th></tr></thead><tbody>{companies.slice(0, 8).map((item) => <tr key={item.project_id}><td><Link className="geo-row-link" to={`/companies/${item.project_id}/strategy`}><strong>{item.company_name}</strong><span>{item.brand_name || item.product_name || '尚未补充品牌信息'}</span></Link></td><td><Status value={item.delivery_status} /></td><td><strong>{pct(item.overall_visibility)}</strong></td><td className="geo-muted">{item.next_action || '进入项目查看'}</td></tr>)}</tbody></table></div>
      </Panel>
      <Panel title="系统与门禁" eyebrow="RUNTIME">
        <div className="geo-check-list"><div><span><ShieldCheck size={16} />无痕环境</span><Status value={Boolean(systemStatus?.stealth_environment?.ok)} /></div><div><span><FileCheck2 size={16} />发布运行时</span><Status value={systemStatus?.publish_runtime?.mode || '未配置'} /></div><div><span><CircleAlert size={16} />待处理错误</span><Status value={taskErrors.length ? `${taskErrors.length} 条待处理` : '无未处理错误'} /></div></div>
        {taskErrors.length > 0 && <div className="geo-error-list">{taskErrors.slice(0, 4).map((error) => {
          const errorId = String(error.error_id ?? error.id);
          const retryable = Boolean(error.retryable) || /publish|detection/i.test(String(error.entity_type ?? ''));
          const retry = async () => { setRetryingError(errorId); try { await retryTaskError(errorId); } finally { setRetryingError(null); } };
          return <div key={errorId}><div><strong>{String(error.error_code ?? error.job_name ?? '运行错误')}</strong><span>{String(error.error_message ?? error.error_text ?? '请查看错误详情')}</span>{error.project_id && <Link className="geo-inline-link" to={`/companies/${String(error.project_id)}/pipeline`}>打开源公司</Link>}</div><div className="geo-action-group">{retryable && <Button onClick={() => void retry()} disabled={retryingError === errorId}>{retryingError === errorId ? '重试中…' : '重试并运行'}</Button>}<Button onClick={() => void resolveError(errorId)}>标记已处理</Button></div></div>;
        })}</div>}
      </Panel>
      </div>
    </>}
  </div>;
};

export default OverviewPage;
