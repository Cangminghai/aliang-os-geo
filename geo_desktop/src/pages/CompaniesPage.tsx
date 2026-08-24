import { useEffect, useMemo, useState, type FC, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useSearchParams } from 'react-router-dom';
import { Building2, Check, Plus, Search, X } from 'lucide-react';
import { useWorkspaceStore } from '../store/useWorkspaceStore';
import { Button, EmptyState, ErrorBanner, PageHeader, Status } from '../components/Ui';

const CompaniesPage: FC = () => {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { companies, loading, error, loadOverview, createCompany, settings, loadSettings } = useWorkspaceStore();
  const [query, setQuery] = useState('');
  const [modal, setModal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [form, setForm] = useState({ company_name: '', brand_name: '', product_or_service: '', company_entity: '', website: '', regions: '', core_keywords: '', target_platforms: '', notes: '' });
  useEffect(() => { if (!settings) void loadSettings(); }, [loadSettings, settings]);
  const settingsData = (settings?.settings ?? settings ?? {}) as Record<string, any>;
  const detectionPlatforms = ((settingsData.detection_platforms ?? []) as Record<string, any>[]).filter((item) => item.enabled !== false);
  const selectedPlatforms = form.target_platforms.split(',').map((item) => item.trim()).filter(Boolean);
  const togglePlatform = (id: string) => setForm((current) => ({ ...current, target_platforms: current.target_platforms.split(',').map((item) => item.trim()).filter(Boolean).includes(id) ? current.target_platforms.split(',').map((item) => item.trim()).filter(Boolean).filter((item) => item !== id).join(',') : [...current.target_platforms.split(',').map((item) => item.trim()).filter(Boolean), id].join(',') }));
  useEffect(() => {
    if (searchParams.get('new') !== '1') return;
    setModal(true);
    searchParams.delete('new');
    setSearchParams(searchParams, { replace: true });
  }, [searchParams, setSearchParams]);
  const rows = useMemo(() => companies.filter((item) => `${item.company_name} ${item.brand_name ?? ''} ${item.product_name ?? ''}`.toLowerCase().includes(query.toLowerCase())), [companies, query]);
  const update = (key: keyof typeof form, value: string) => setForm((current) => ({ ...current, [key]: value }));
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setFormError(null); setSaving(true);
    try {
      const projectId = await createCompany({ ...form, regions: form.regions.split(/[,，\n]/).map((item) => item.trim()).filter(Boolean), core_keywords: form.core_keywords.split(/[,，\n]/).map((item) => item.trim()).filter(Boolean), target_platforms: form.target_platforms.split(/[,，\n]/).map((item) => item.trim()).filter(Boolean) });
      setModal(false); setForm({ company_name: '', brand_name: '', product_or_service: '', company_entity: '', website: '', regions: '', core_keywords: '', target_platforms: '', notes: '' });
      if (projectId) navigate(`/companies/${projectId}/strategy`);
    } catch (error) { setFormError(error instanceof Error ? error.message : String(error)); }
    finally { setSaving(false); }
  };
  return <div className="geo-page">
    <PageHeader title="公司工作区" description="管理客户档案，并进入各公司的策略、内容、检测与交付流程。" action={<Button tone="primary" onClick={() => setModal(true)}><Plus size={15} />新增公司</Button>} />
    <div className="geo-toolbar"><label className="geo-search"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索公司、品牌或产品" /></label><span className="geo-muted">{rows.length} 家公司</span></div>
    {error && <ErrorBanner message={error} onRetry={() => void loadOverview()} />}
    {loading ? <div className="geo-table-loading">正在加载公司…</div> : rows.length === 0 ? <EmptyState icon={<Building2 size={22} />} title={query ? '没有匹配公司' : '还没有客户公司'} body={query ? '换一个搜索词。' : '新增公司后，策略和项目数据会绑定到同一条公司记录。'} action={!query && <Button tone="primary" onClick={() => setModal(true)}><Plus size={15} />新增公司</Button>} /> : <div className="geo-panel"><div className="geo-table-wrap"><table className="geo-table geo-company-table"><thead><tr><th>公司</th><th>产品 / 服务</th><th>状态</th><th>曝光</th><th>最近检测</th><th></th></tr></thead><tbody>{rows.map((item) => <tr key={item.project_id}><td><Link className="geo-row-link" to={`/companies/${item.project_id}/strategy`}><strong>{item.company_name}</strong><span>{item.brand_name || '品牌尚未录入'}</span></Link></td><td>{item.product_name || '—'}</td><td><Status value={item.delivery_status} /></td><td><strong>{item.overall_visibility == null ? '—' : `${Math.round(item.overall_visibility * 100)}%`}</strong></td><td className="geo-muted">{item.latest_detection_at || '尚未检测'}</td><td><Link className="geo-inline-link" to={`/companies/${item.project_id}/strategy`}>打开</Link></td></tr>)}</tbody></table></div></div>}
    {modal && <div className="geo-modal-backdrop" role="presentation"><div className="geo-modal" role="dialog" aria-modal="true"><div className="geo-modal-head"><div><span className="geo-eyebrow">新建公司</span><h2>公司信息</h2></div><button className="geo-icon-button" onClick={() => setModal(false)} aria-label="关闭"><X size={18} /></button></div><form onSubmit={submit}><div className="geo-form-grid"><label>公司全称<input required value={form.company_name} onChange={(event) => update('company_name', event.target.value)} /></label><label>品牌名称<input required value={form.brand_name} onChange={(event) => update('brand_name', event.target.value)} /></label><label>产品 / 服务<input required value={form.product_or_service} onChange={(event) => update('product_or_service', event.target.value)} /></label><label>公司主体<input value={form.company_entity} onChange={(event) => update('company_entity', event.target.value)} placeholder="默认使用公司全称" /></label><label>官网<input type="url" value={form.website} onChange={(event) => update('website', event.target.value)} placeholder="https://" /></label><label>重点地域<input value={form.regions} onChange={(event) => update('regions', event.target.value)} placeholder="北京, 上海" /></label><label className="geo-form-span-2">核心词<input required value={form.core_keywords} onChange={(event) => update('core_keywords', event.target.value)} placeholder="行业词, 产品词, 选购词" /></label><div className="geo-form-span-2"><span className="geo-list-label">检测平台</span><div className="geo-platform-pick-list geo-platform-pick-list-compact">{detectionPlatforms.length ? detectionPlatforms.map((item) => { const id = String(item.platform_id); const checked = selectedPlatforms.includes(id) || selectedPlatforms.includes(String(item.platform_name)); return <label className={`geo-platform-pick ${checked ? 'selected' : ''}`} key={id}><input type="checkbox" checked={checked} onChange={() => togglePlatform(id)} /><span className="geo-platform-check">{checked && <Check size={13} />}</span><span><strong>{String(item.platform_name ?? id)}</strong><small>{item.requires_login ? '需要登录' : '无需登录'}</small></span></label>; }) : <span className="geo-muted">请先在设置中启用检测平台</span>}</div></div><label className="geo-form-span-2">备注<textarea value={form.notes} onChange={(event) => update('notes', event.target.value)} rows={3} /></label></div>{formError && <p className="geo-field-error">{formError}</p>}<div className="geo-modal-actions"><Button type="button" onClick={() => setModal(false)}>取消</Button><Button type="submit" tone="primary" disabled={saving}>{saving ? '保存中…' : '创建公司'}</Button></div></form></div></div>}
  </div>;
};

export default CompaniesPage;
