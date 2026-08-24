import { useState, type FC } from 'react';
import { ClipboardCheck, FileDown, Link2, RefreshCw, ShieldCheck, Split } from 'lucide-react';
import { useWorkspaceStore } from '../../store/useWorkspaceStore';
import { Button, ConfirmDialog, EmptyState, Metric, Panel, Status } from '../../components/Ui';

const DeliveryTab: FC = () => {
  const { deliveryWorkspace, buildBranchDecision, prepareRegeneration, buildDeliveryReport, verifyStealth, runLinkHealthCheck } = useWorkspaceStore();
  const [busy, setBusy] = useState<string | null>(null);
  const [stealthMode, setStealthMode] = useState<'manual' | 'mock'>('manual');
  const [confirmReport, setConfirmReport] = useState(false);
  const score = deliveryWorkspace?.scorecard ?? {};
  const gate = deliveryWorkspace?.delivery_gate ?? {};
  const checks = gate.checks ?? [];
  const lowKeywords = deliveryWorkspace?.low_exposure_keywords ?? [];
  const advice = deliveryWorkspace?.republish_advice ?? [];
  const act = async (key: string, callback: () => Promise<unknown>) => { setBusy(key); try { await callback(); } finally { setBusy(null); } };
  return <div className="geo-tab-content">
    <div className="geo-section-intro"><div><h2>交付核验</h2><p>交付状态由基线、链接、无痕环境、检测证据和错误队列共同证明。</p></div><Button tone="primary" onClick={() => gate.ready ? void act('report', () => buildDeliveryReport('delivery')) : setConfirmReport(true)} disabled={busy !== null}><FileDown size={15} />{busy === 'report' ? '生成中…' : '生成交付报告'}</Button></div>
    <div className="geo-metric-grid geo-metric-grid-compact"><Metric label="整体曝光" value={`${Math.round(Number(score.overall_visibility ?? 0) * 100)}%`} tone="blue" /><Metric label="平均提及" value={`${Math.round(Number(score.average_mention ?? 0) * 100)}%`} tone="good" /><Metric label="关键词达标" value={`${score.brand_hit_keywords ?? 0} / ${score.total_keywords ?? 0}`} /><Metric label="门禁" value={gate.ready ? '通过' : '未通过'} tone={gate.ready ? 'good' : 'warn'} /></div>
    <div className="geo-grid-2"><Panel title="交付门禁" eyebrow="DELIVERY GATE" action={<Status value={gate.ready ? '已通过' : '待处理'} />}><div className="geo-gate-list">{checks.length ? checks.map((check: any) => <div key={String(check.key ?? check.gate_key)}><span>{check.ok ? <ShieldCheck size={16} /> : <ClipboardCheck size={16} />}{String(check.label ?? check.gate_label ?? check.key)}</span><div><Status value={Boolean(check.ok)} /><small>{String(check.message ?? '')}</small></div></div>) : <EmptyState title="门禁数据尚未生成" body="刷新公司工作区以读取当前交付门禁。" />}</div>{gate.summary && <p className="geo-gate-summary">{String(gate.summary)}</p>}</Panel><Panel title="闭环动作" eyebrow="NEXT ACTIONS"><div className="geo-action-list"><label className="geo-inline-select">无痕验证模式<select value={stealthMode} onChange={(event) => setStealthMode(event.target.value as 'manual' | 'mock')}><option value="manual">人工验收</option><option value="mock">本地 smoke</option></select></label><Button onClick={() => void act('stealth', () => verifyStealth(stealthMode))} disabled={busy !== null}><ShieldCheck size={15} />验证无痕环境</Button><Button onClick={() => void act('links', runLinkHealthCheck)} disabled={busy !== null}><Link2 size={15} />运行链接巡检</Button><Button onClick={() => void act('branch', buildBranchDecision)} disabled={busy !== null}><Split size={15} />运行分支判断</Button><Button onClick={() => void act('regen', prepareRegeneration)} disabled={busy !== null}><RefreshCw size={15} />准备补发任务</Button></div><div className="geo-advice-list">{advice.map((item: any) => <p key={String(item)}>{String(item)}</p>)}</div></Panel></div>
    <div className="geo-grid-2"><Panel title="低曝光关键词" eyebrow="KEYWORD GAPS">{lowKeywords.length ? <div className="geo-gap-list">{lowKeywords.map((item: any) => <div key={String(item.keyword_id)}><strong>{String(item.keyword)}</strong><span>曝光 {Math.round(Number(item.exposure_rate ?? 0) * 100)}% · 提及 {Math.round(Number(item.mention_rate ?? 0) * 100)}%</span><Status value={item.action} /></div>)}</div> : <EmptyState title="没有低曝光关键词" body="当前交付工作区没有返回需要补发的关键词。" />}</Panel><Panel title="链接与回执" eyebrow="PUBLISH RECEIPTS"><div className="geo-gap-list">{(deliveryWorkspace?.link_checks ?? []).length ? deliveryWorkspace!.link_checks!.slice(0, 12).map((item: any, index: number) => <div key={String(item.receipt_id ?? index)}><strong>{String(item.publish_url ?? '未提供链接')}</strong><Status value={item.link_status} /></div>) : <EmptyState title="尚无发布回执" body="发布队列完成后，回执和链接存活状态会出现在这里。" />}</div></Panel></div>
    {confirmReport && <ConfirmDialog title="门禁尚未通过" body="当前报告会以人工复核状态生成，不能作为正式交付凭证。确认继续生成吗？" confirmLabel="生成复核报告" onCancel={() => setConfirmReport(false)} onConfirm={() => { setConfirmReport(false); void act('report', () => buildDeliveryReport('manual_review')); }} />}
  </div>;
};

export default DeliveryTab;
