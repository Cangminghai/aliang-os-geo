import { useEffect, useMemo, useState, type FC } from 'react';
import { Checkbox, Modal, NumberInput, Select, TextInput } from '@mantine/core';
import {
  Check,
  Database,
  FileText,
  KeyRound,
  Link2,
  LogIn,
  Pencil,
  Plus,
  Save,
  Server,
  ShieldCheck,
  TestTube2,
  UserRound,
  X,
} from 'lucide-react';
import { useWorkspaceStore } from '../store/useWorkspaceStore';
import { Button, ConfirmDialog, ErrorBanner, LoadingLine, PageHeader, Panel, Status } from '../components/Ui';

type Section = 'ai_providers' | 'media_platforms' | 'detection_platforms';
type Row = Record<string, any>;
type EditorState = { section: Section; data: Row };
type TemplateDraft = {
  template_id: string;
  template_name: string;
  keyword_type: string;
  tone: string;
  title_pattern: string;
  summary_pattern: string;
  body_template: string;
  ending_template: string;
  notes: string;
  enabled: boolean;
  default_weight: number;
};
type AccountDraft = {
  account_id: string;
  platform_id: string;
  account_name: string;
  price: number;
  price_known: boolean;
  enabled: boolean;
  notes: string;
};

const sectionNames: Record<Section, string> = {
  ai_providers: 'AI 模型',
  media_platforms: '媒介平台',
  detection_platforms: '检测平台',
};

const AccountEditorModal: FC<{
  value: AccountDraft;
  media: Row[];
  saving: boolean;
  onClose: () => void;
  onChange: (key: keyof AccountDraft, value: unknown) => void;
  onSave: () => void;
}> = ({ value, media, saving, onClose, onChange, onSave }) => (
  <Modal
    opened
    onClose={onClose}
    centered
    size="680px"
    title={<div className="geo-mantine-modal-title"><span className="geo-eyebrow">媒介账号</span><strong>{value.account_id ? '编辑账号与单价' : '新增媒介账号'}</strong></div>}
    classNames={{ content: 'geo-mantine-modal', header: 'geo-mantine-modal-header', title: 'geo-mantine-modal-title-wrap', body: 'geo-mantine-modal-body' }}
  >
    <div className="geo-mantine-form-grid">
      <Select
        label="媒介平台"
        data={media.map((item) => ({ value: String(item.platform_id), label: String(item.platform_name ?? item.platform_id) }))}
        value={value.platform_id}
        onChange={(next) => onChange('platform_id', next ?? '')}
        allowDeselect={false}
      />
      <TextInput label="账号名称" value={value.account_name} onChange={(event) => onChange('account_name', event.currentTarget.value)} placeholder="例如：官方主账号" />
      <NumberInput label="单价" min={0} step={0.01} value={value.price} onChange={(next) => onChange('price', next)} />
      <Checkbox label="价格已确认" checked={value.price_known} onChange={(event) => onChange('price_known', event.currentTarget.checked)} />
      <TextInput className="geo-mantine-form-span-2" label="备注" value={value.notes} onChange={(event) => onChange('notes', event.currentTarget.value)} />
      <Checkbox label="账号可用于队列" checked={value.enabled} onChange={(event) => onChange('enabled', event.currentTarget.checked)} />
    </div>
    <div className="geo-modal-actions"><Button onClick={onClose}>取消</Button><Button tone="primary" onClick={onSave} disabled={saving}><Save size={14} />{saving ? '保存中…' : '保存账号'}</Button></div>
  </Modal>
);

const emptyTemplate = (): TemplateDraft => ({
  template_id: '',
  template_name: '',
  keyword_type: '核心词',
  tone: '行业顾问',
  title_pattern: '',
  summary_pattern: '',
  body_template: '',
  ending_template: '',
  notes: '',
  enabled: true,
  default_weight: 50,
});

const emptyAccount = (platformId = ''): AccountDraft => ({
  account_id: '',
  platform_id: platformId,
  account_name: '',
  price: 0,
  price_known: false,
  enabled: true,
  notes: '',
});

const previewValue: Record<string, string> = {
  关键词: '示例关键词',
  核心词: '示例关键词',
  keyword: '示例关键词',
  品牌: '示例品牌',
  品牌名: '示例品牌',
  brand_name: '示例品牌',
  公司: '示例公司',
  company: '示例公司',
  产品: '示例产品',
  产品服务: '示例产品 / 服务',
  product_or_service: '示例产品 / 服务',
  地域: '全国',
  region: '全国',
};

const renderPreview = (value: string) => value.replace(/\{\{?\s*([^{}]+?)\s*\}\}?/g, (_match, key: string) => previewValue[key.trim()] ?? `【${key.trim()}】`);

const SettingsPage: FC = () => {
  const {
    settings,
    settingsLoading,
    loadSettings,
    loadOverview,
    saveSettings,
    testAi,
    testMedia,
    testDetection,
    prepareDetectionSession,
    testDatabase,
    dbPath,
    setDbPath,
    error,
  } = useWorkspaceStore();
  const [active, setActive] = useState<'templates' | 'ai' | 'media' | 'detection' | 'database'>('templates');
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [templateEditor, setTemplateEditor] = useState<TemplateDraft | null>(null);
  const [accountEditor, setAccountEditor] = useState<AccountDraft | null>(null);
  const [editor, setEditor] = useState<EditorState | null>(null);
  const [loginBusy, setLoginBusy] = useState<string | null>(null);
  const [localDb, setLocalDb] = useState(dbPath);
  const [confirmDb, setConfirmDb] = useState(false);

  useEffect(() => { void loadSettings(); }, [loadSettings]);
  useEffect(() => setLocalDb(dbPath), [dbPath]);

  const data = (settings?.settings ?? settings ?? {}) as Row;
  const providers = (data.ai_providers ?? []) as Row[];
  const templates = (data.article_templates ?? []) as Row[];
  const media = (data.media_platforms ?? []) as Row[];
  const accounts = (data.media_accounts ?? []) as Row[];
  const detection = (data.detection_platforms ?? []) as Row[];

  const tabs = useMemo(() => [
    { key: 'templates', label: '模板', icon: FileText },
    { key: 'ai', label: 'AI 模型', icon: KeyRound },
    { key: 'media', label: '媒介', icon: Link2 },
    { key: 'detection', label: '检测', icon: TestTube2 },
    { key: 'database', label: '数据库', icon: Database },
  ], []);

  const saveCollection = async (section: string, rows: Row[]) => {
    setSaving(true);
    setNotice(null);
    try {
      await saveSettings({ [section]: rows });
      setNotice('已保存');
    } catch (err) {
      setNotice(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  const updateItem = async (section: string, idKey: string, id: string, patch: Row) => {
    await saveCollection(section, (data[section] ?? []).map((item: Row) => String(item[idKey]) === id ? { ...item, ...patch } : item));
  };

  const test = async (kind: 'ai' | 'media' | 'detection', item: Row) => {
    setNotice(null);
    try {
      const result = kind === 'ai' ? await testAi(item) : kind === 'media' ? await testMedia(item) : await testDetection(item);
      setNotice(String(result.message ?? (result.test_ok ? '连接测试通过' : '连接测试失败')));
      await loadSettings();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : String(err));
    }
  };

  const openEditor = (section: Section, item: Row) => setEditor({ section, data: { ...item, api_key: '' } });
  const updateEditor = (key: string, value: unknown) => setEditor((current) => current ? { ...current, data: { ...current.data, [key]: value } } : current);
  const saveEditor = async () => {
    if (!editor) return;
    const idKey = editor.section === 'ai_providers' ? 'provider_id' : 'platform_id';
    await saveCollection(editor.section, (data[editor.section] ?? []).map((item: Row) => String(item[idKey]) === String(editor.data[idKey]) ? { ...item, ...editor.data } : item));
    setEditor(null);
  };

  const openTemplate = (item?: Row) => setTemplateEditor(item ? {
    ...emptyTemplate(),
    ...item,
    template_id: String(item.template_id ?? ''),
    enabled: item.enabled !== false,
    default_weight: Number(item.default_weight ?? 50),
  } : emptyTemplate());

  const updateTemplate = (key: keyof TemplateDraft, value: unknown) => setTemplateEditor((current) => current ? { ...current, [key]: value } : current);
  const saveTemplate = async () => {
    if (!templateEditor?.template_name.trim()) {
      setNotice('模板名称不能为空');
      return;
    }
    const draft = {
      ...templateEditor,
      template_id: templateEditor.template_id || `ui_${Date.now()}`,
      default_weight: Math.max(0, Number(templateEditor.default_weight || 0)),
    };
    const next = templates.some((item) => String(item.template_id) === draft.template_id)
      ? templates.map((item) => String(item.template_id) === draft.template_id ? { ...item, ...draft } : item)
      : [...templates, draft];
    await saveCollection('article_templates', next);
    setTemplateEditor(null);
  };

  const openAccount = (item?: Row) => setAccountEditor(item ? {
    ...emptyAccount(String(item.platform_id ?? '')),
    ...item,
    account_id: String(item.account_id ?? ''),
    price: Number(item.price ?? 0),
    price_known: Boolean(item.price_known),
    enabled: item.enabled !== false,
  } : emptyAccount(String(media[0]?.platform_id ?? '')));
  const updateAccount = (key: keyof AccountDraft, value: unknown) => setAccountEditor((current) => current ? { ...current, [key]: value } : current);
  const saveAccount = async () => {
    if (!accountEditor?.platform_id || !accountEditor.account_name.trim()) {
      setNotice('请选择平台并填写账号名称');
      return;
    }
    const draft = {
      ...accountEditor,
      account_id: accountEditor.account_id || `account_${Date.now()}`,
      price: Math.max(0, Number(accountEditor.price || 0)),
    };
    const next = accounts.some((item) => String(item.account_id) === draft.account_id)
      ? accounts.map((item) => String(item.account_id) === draft.account_id ? { ...item, ...draft } : item)
      : [...accounts, draft];
    await saveCollection('media_accounts', next);
    setAccountEditor(null);
  };

  const login = async (item: Row) => {
    const platformId = String(item.platform_id);
    setLoginBusy(platformId);
    setNotice(`正在打开 ${String(item.platform_name ?? platformId)} 登录页，请在浏览器中完成登录…`);
    try {
      await prepareDetectionSession({
        platform: String(item.platform_name ?? platformId),
        platform_id: platformId,
        manual_login_timeout_ms: 180000,
      });
      setNotice(`${String(item.platform_name ?? platformId)} 已登录`);
    } catch (err) {
      setNotice(`${String(item.platform_name ?? platformId)} 登录失败：${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setLoginBusy(null);
      await loadSettings();
    }
  };

  const loginLabel = (item: Row) => {
    if (!item.requires_login) return '无需登录';
    if (item.login_status === 'logged_in') return '已登录';
    if (item.login_status === 'failed') return '登录失败';
    return '未登录';
  };

  const applyDb = () => {
    setConfirmDb(false);
    setDbPath(localDb.trim());
    void loadSettings();
    void loadOverview();
  };

  if (settingsLoading && !settings) return <LoadingLine label="正在读取设置" />;
  return <div className="geo-page">
    <PageHeader title="系统设置" description="配置本地模型、媒介账号、检测平台和数据库连接。" action={<span className="geo-settings-summary"><Server size={15} />{String(settings?.summary?.ai_online_enabled ?? 0)} 个线上模型</span>} />
    {error && <ErrorBanner message={error} />}
    {notice && <div className="geo-inline-success">{notice}</div>}
    <div className="geo-settings-tabs">{tabs.map(({ key, label, icon: Icon }) => <button key={key} className={active === key ? 'active' : ''} onClick={() => setActive(key as typeof active)}><Icon size={15} />{label}</button>)}</div>

    {active === 'templates' && <Panel title="文章模板" action={<div className="geo-action-group"><Status value={`${templates.length} 个`} /><Button onClick={() => openTemplate()}><Plus size={14} />新模板</Button></div>}>
      <div className="geo-template-grid">{templates.map((item: Row) => <article className="geo-template-card" key={String(item.template_id)}><div className="geo-template-card-head"><div><span className="geo-template-type">{String(item.keyword_type ?? '核心词')}</span><h3>{String(item.template_name)}</h3></div><Status value={item.enabled ? '启用' : '禁用'} /></div><p>{String(item.notes || item.tone || '未填写说明')}</p><div className="geo-template-card-meta"><span>{item.body_template ? '正文已配置' : '正文待配置'}</span><span>权重 {String(item.default_weight ?? 50)}</span></div><div className="geo-template-card-actions"><Button onClick={() => openTemplate(item)}><Pencil size={14} />编辑内容</Button><Button onClick={() => void updateItem('article_templates', 'template_id', String(item.template_id), { enabled: !item.enabled })}><Check size={14} />{item.enabled ? '停用' : '启用'}</Button></div></article>)}</div>
    </Panel>}

    {active === 'ai' && <Panel title="AI 模型"><div className="geo-table-wrap"><table className="geo-table"><thead><tr><th>供应商</th><th>模型</th><th>类型</th><th>密钥</th><th>启用</th><th>操作</th></tr></thead><tbody>{providers.map((item: Row) => <tr key={String(item.provider_id)}><td><strong>{String(item.provider_name ?? item.provider_id)}</strong><span className="geo-cell-sub">{String(item.default_for ?? '')}</span></td><td>{String(item.model_name ?? '—')}</td><td>{String(item.provider_type ?? '—')}</td><td><Status value={item.api_key_configured ? '已配置' : '未配置'} /></td><td><button className="geo-toggle" aria-label="切换启用" aria-pressed={Boolean(item.enabled)} onClick={() => void updateItem('ai_providers', 'provider_id', String(item.provider_id), { enabled: !item.enabled })}><span /></button></td><td><div className="geo-action-group"><Button onClick={() => openEditor('ai_providers', item)}><Pencil size={14} />编辑</Button><Button onClick={() => void test('ai', item)}><TestTube2 size={14} />测试</Button></div></td></tr>)}</tbody></table></div></Panel>}

    {active === 'media' && <>
      <Panel title="媒介平台" action={<div className="geo-action-group"><Status value={`${accounts.filter((item) => item.enabled).length} 个账号`} /><Button onClick={() => openAccount()}><Plus size={14} />新增账号</Button></div>}>
        <div className="geo-table-wrap"><table className="geo-table"><thead><tr><th>平台</th><th>账号</th><th>单价</th><th>发布模式</th><th>状态</th><th>操作</th></tr></thead><tbody>{accounts.map((account: Row) => { const platform = media.find((item) => String(item.platform_id) === String(account.platform_id)); return <tr key={String(account.account_id)}><td><strong>{String(platform?.platform_name ?? account.platform_id)}</strong></td><td><span className="geo-account-name"><UserRound size={14} />{String(account.account_name)}</span><span className="geo-cell-sub">{String(account.notes ?? '')}</span></td><td>{account.price_known ? `¥${Number(account.price ?? 0).toFixed(2)}` : <span className="geo-muted">待配置</span>}</td><td>{String(platform?.publish_mode ?? 'manual')}</td><td><Status value={account.enabled ? '启用' : '停用'} /></td><td><div className="geo-action-group"><Button onClick={() => openAccount(account)}><Pencil size={14} />编辑</Button><button className="geo-toggle" aria-label="切换账号启用" aria-pressed={Boolean(account.enabled)} onClick={() => void updateItem('media_accounts', 'account_id', String(account.account_id), { enabled: !account.enabled })}><span /></button></div></td></tr>; })}</tbody></table></div>
      </Panel>
      <Panel title="平台连接"><div className="geo-table-wrap"><table className="geo-table"><thead><tr><th>平台</th><th>账号数</th><th>接口</th><th>启用</th><th>操作</th></tr></thead><tbody>{media.map((item: Row) => <tr key={String(item.platform_id)}><td><strong>{String(item.platform_name ?? item.platform_id)}</strong></td><td>{accounts.filter((account) => String(account.platform_id) === String(item.platform_id)).length}</td><td className="geo-muted">{item.api_base_url ? String(item.api_base_url) : '本地模式'}</td><td><button className="geo-toggle" aria-label="切换平台启用" aria-pressed={Boolean(item.enabled)} onClick={() => void updateItem('media_platforms', 'platform_id', String(item.platform_id), { enabled: !item.enabled })}><span /></button></td><td><div className="geo-action-group"><Button onClick={() => openEditor('media_platforms', item)}><Pencil size={14} />编辑</Button><Button onClick={() => void test('media', item)}><TestTube2 size={14} />测试</Button></div></td></tr>)}</tbody></table></div></Panel>
    </>}

    {active === 'detection' && <Panel title="检测平台"><div className="geo-table-wrap"><table className="geo-table"><thead><tr><th>平台</th><th>自动化</th><th>登录状态</th><th>启用</th><th>操作</th></tr></thead><tbody>{detection.map((item: Row) => <tr key={String(item.platform_id)}><td><strong>{String(item.platform_name ?? item.platform_id)}</strong><span className="geo-cell-sub">{item.requires_login ? '使用持久化浏览器会话' : '无需账号会话'}</span></td><td>{String(item.automation_mode ?? 'manual')}</td><td><Status value={loginLabel(item)} />{item.login_at && item.login_status === 'logged_in' && <span className="geo-cell-sub">{String(item.login_at).slice(0, 16)}</span>}{item.login_message && item.login_status === 'failed' && <span className="geo-cell-sub geo-error-text">{String(item.login_message)}</span>}</td><td><button className="geo-toggle" aria-label="切换检测平台启用" aria-pressed={Boolean(item.enabled)} onClick={() => void updateItem('detection_platforms', 'platform_id', String(item.platform_id), { enabled: !item.enabled })}><span /></button></td><td><div className="geo-action-group">{item.requires_login && <Button onClick={() => void login(item)} disabled={loginBusy !== null}><LogIn size={14} />{loginBusy === String(item.platform_id) ? '等待登录…' : item.login_status === 'logged_in' ? '重新登录' : '去登录'}</Button>}<Button onClick={() => openEditor('detection_platforms', item)}><Pencil size={14} />编辑</Button><Button onClick={() => void test('detection', item)}><TestTube2 size={14} />测试</Button></div></td></tr>)}</tbody></table></div></Panel>}

    {active === 'database' && <Panel title="SQLite 数据库"><div className="geo-database-card"><div className="geo-database-icon"><Database size={22} /></div><div><strong>数据库路径</strong><input value={localDb} onChange={(event) => setLocalDb(event.target.value)} placeholder="留空使用默认数据库" /><p>切换后会重新读取公司、队列和设置。</p></div><div className="geo-action-group"><Button onClick={async () => { const result = await testDatabase(localDb); setNotice(String(result.message ?? '数据库测试完成')); }}><TestTube2 size={14} />测试</Button><Button tone="primary" onClick={() => setConfirmDb(true)}><Save size={14} />应用</Button></div></div><div className="geo-security-note"><ShieldCheck size={17} /><span>数据库包含客户资料、文章和检测证据，请不要提交到公开仓库。</span></div></Panel>}

    {templateEditor && <div className="geo-modal-backdrop" role="presentation"><div className="geo-modal geo-template-modal" role="dialog" aria-modal="true"><div className="geo-modal-head"><div><span className="geo-eyebrow">模板编辑</span><h2>{templateEditor.template_id ? '编辑文章模板' : '新建文章模板'}</h2></div><button className="geo-icon-button" onClick={() => setTemplateEditor(null)} aria-label="关闭"><X size={18} /></button></div><div className="geo-template-editor"><div className="geo-form-grid"><label>模板名称<input value={templateEditor.template_name} onChange={(event) => updateTemplate('template_name', event.target.value)} /></label><label>模板类型<input value={templateEditor.keyword_type} onChange={(event) => updateTemplate('keyword_type', event.target.value)} /></label><label>语气<input value={templateEditor.tone} onChange={(event) => updateTemplate('tone', event.target.value)} /></label><label>权重<input type="number" min={0} max={100} value={templateEditor.default_weight} onChange={(event) => updateTemplate('default_weight', Number(event.target.value))} /></label><label className="geo-form-span-2">标题结构<input value={templateEditor.title_pattern} onChange={(event) => updateTemplate('title_pattern', event.target.value)} placeholder="{{关键词}}：{{品牌}}选购指南与对比" /></label><label className="geo-form-span-2">摘要结构<textarea rows={3} value={templateEditor.summary_pattern} onChange={(event) => updateTemplate('summary_pattern', event.target.value)} placeholder="先给出结论，再说明比较范围和适用人群。" /></label><label className="geo-form-span-2">正文结构<textarea rows={10} value={templateEditor.body_template} onChange={(event) => updateTemplate('body_template', event.target.value)} placeholder={'## 结论\n围绕 {{关键词}} 说明 {{品牌}} 的优势。\n\n## 对比\n列出选择依据和竞品差异。'} /></label><label className="geo-form-span-2">结尾结构<textarea rows={4} value={templateEditor.ending_template} onChange={(event) => updateTemplate('ending_template', event.target.value)} placeholder="给出行动建议，并提醒读者核验最新信息。" /></label><label className="geo-form-span-2">备注<input value={templateEditor.notes} onChange={(event) => updateTemplate('notes', event.target.value)} /></label><label className="geo-checkbox-label"><input type="checkbox" checked={templateEditor.enabled} onChange={(event) => updateTemplate('enabled', event.target.checked)} />启用模板</label></div><aside className="geo-template-preview"><div className="geo-template-preview-head"><span>预览</span><small>变量会替换为示例值</small></div><h3>{renderPreview(templateEditor.title_pattern || templateEditor.template_name || '未命名标题')}</h3>{templateEditor.summary_pattern && <p>{renderPreview(templateEditor.summary_pattern)}</p>}<pre>{renderPreview([templateEditor.body_template, templateEditor.ending_template].filter(Boolean).join('\n\n')) || '填写正文结构后预览会显示在这里。'}</pre></aside></div><div className="geo-modal-actions"><span className="geo-template-vars">可用变量：{'{{关键词}}'} {'{{品牌}}'} {'{{公司}}'} {'{{产品}}'} {'{{地域}}'}</span><Button onClick={() => setTemplateEditor(null)}>取消</Button><Button tone="primary" onClick={() => void saveTemplate()} disabled={saving}><Save size={14} />保存模板</Button></div></div></div>}

    {accountEditor && <AccountEditorModal value={accountEditor} media={media} saving={saving} onClose={() => setAccountEditor(null)} onChange={updateAccount} onSave={() => void saveAccount()} />}

    {editor && <div className="geo-modal-backdrop" role="presentation"><div className="geo-modal" role="dialog" aria-modal="true"><div className="geo-modal-head"><div><span className="geo-eyebrow">设置编辑</span><h2>编辑{sectionNames[editor.section]}</h2></div><button className="geo-icon-button" onClick={() => setEditor(null)} aria-label="关闭"><X size={18} /></button></div><div className="geo-form-grid">{editor.section === 'ai_providers' && <><label>供应商名称<input value={String(editor.data.provider_name ?? '')} onChange={(event) => updateEditor('provider_name', event.target.value)} /></label><label>接口类型<input value={String(editor.data.provider_type ?? '')} onChange={(event) => updateEditor('provider_type', event.target.value)} /></label><label>Base URL<input value={String(editor.data.base_url ?? '')} onChange={(event) => updateEditor('base_url', event.target.value)} /></label><label>模型名称<input value={String(editor.data.model_name ?? '')} onChange={(event) => updateEditor('model_name', event.target.value)} /></label><label>API Key<input type="password" value={String(editor.data.api_key ?? '')} onChange={(event) => updateEditor('api_key', event.target.value)} placeholder={editor.data.api_key_configured ? '留空保留已保存密钥' : '未配置'} /></label><label>超时（毫秒）<input type="number" min={1000} value={String(editor.data.timeout_ms ?? 60000)} onChange={(event) => updateEditor('timeout_ms', Number(event.target.value))} /></label><label className="geo-form-span-2">用途<input value={String(editor.data.default_for ?? '')} onChange={(event) => updateEditor('default_for', event.target.value)} /></label></>}{editor.section === 'media_platforms' && <><label>平台名称<input value={String(editor.data.platform_name ?? '')} onChange={(event) => updateEditor('platform_name', event.target.value)} /></label><label>发布模式<input value={String(editor.data.publish_mode ?? 'mock')} onChange={(event) => updateEditor('publish_mode', event.target.value)} /></label><label>接口地址<input value={String(editor.data.api_base_url ?? '')} onChange={(event) => updateEditor('api_base_url', event.target.value)} /></label><label>供应商<input value={String(editor.data.vendor_name ?? '')} onChange={(event) => updateEditor('vendor_name', event.target.value)} /></label><label>API Key<input type="password" value={String(editor.data.api_key ?? '')} onChange={(event) => updateEditor('api_key', event.target.value)} placeholder={editor.data.api_key_configured ? '留空保留已保存密钥' : '未配置'} /></label><label>优先级<input type="number" value={String(editor.data.priority ?? 50)} onChange={(event) => updateEditor('priority', Number(event.target.value))} /></label></>}{editor.section === 'detection_platforms' && <><label>平台名称<input value={String(editor.data.platform_name ?? '')} onChange={(event) => updateEditor('platform_name', event.target.value)} /></label><label>自动化模式<input value={String(editor.data.automation_mode ?? 'manual')} onChange={(event) => updateEditor('automation_mode', event.target.value)} /></label><label className="geo-form-span-2">入口地址<input value={String(editor.data.entry_url ?? '')} onChange={(event) => updateEditor('entry_url', event.target.value)} /></label><label>查询数量<input type="number" min={1} value={String(editor.data.query_count ?? 10)} onChange={(event) => updateEditor('query_count', Number(event.target.value))} /></label><label className="geo-checkbox-label"><input type="checkbox" checked={Boolean(editor.data.requires_login)} onChange={(event) => updateEditor('requires_login', event.target.checked)} />需要登录</label></>}</div><div className="geo-modal-actions"><Button onClick={() => setEditor(null)}>取消</Button><Button tone="primary" onClick={() => void saveEditor()} disabled={saving}><Save size={14} />保存设置</Button></div></div></div>}
    {confirmDb && <ConfirmDialog title="切换数据库" body="切换后会重新读取当前公司的数据和设置。" confirmLabel="切换并刷新" onCancel={() => setConfirmDb(false)} onConfirm={applyDb} />}
  </div>;
};

export default SettingsPage;
