import { useMemo, useState, type FC } from 'react';
import { Activity, CircleAlert, CircleCheck, CircleX, ExternalLink, Eye, Play, ShieldCheck } from 'lucide-react';
import { useWorkspaceStore } from '../../store/useWorkspaceStore';
import { Button, EmptyState, Metric, Panel, Status } from '../../components/Ui';

const DetectionTab: FC = () => {
  const { deliveryWorkspace, snapshot, runDetection } = useWorkspaceStore();
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<any | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const results = deliveryWorkspace?.detection_results ?? snapshot?.detection_results ?? [];
  const tasks = deliveryWorkspace?.detection_tasks ?? snapshot?.detection_tasks ?? [];
  const sessions = deliveryWorkspace?.exposure_sessions ?? [];
  const problemText = (item: any) => {
    const explicit = String(item.error_message ?? item.error_code ?? '').trim();
    if (explicit) return explicit;
    const fromNotes = String(item.notes ?? '').match(/error=(.*)$/i)?.[1]?.trim();
    if (fromNotes) return fromNotes;
    return /异常|失败|错误/i.test(String(item.judgement ?? item.status ?? '')) ? String(item.response_summary ?? '检测未返回有效结果') : '';
  };
  const keywordById = new Map((snapshot?.keywords ?? []).map((item: any) => [String(item.keyword_id), String(item.keyword ?? '')]));
  const metrics = useMemo(() => {
    const failed = results.filter((item: any) => /失败|异常|错误/i.test(String(item.judgement ?? item.status ?? '')) || item.error_message).length;
    const successful = results.filter((item: any) => /通过|成功|达标|正常/i.test(String(item.judgement ?? item.status ?? ''))).length;
    return { exposure: results.length ? results.reduce((sum: number, item: any) => sum + Number(item.exposure_score ?? item.overall_score ?? 0), 0) / results.length : 0, mention: results.length ? results.reduce((sum: number, item: any) => sum + Number(item.mention_score ?? 0), 0) / results.length : 0, failed, successful, pending: Math.max(0, results.length - failed - successful) };
  }, [results]);
  const run = async () => { setBusy(true); setNotice(null); try { await runDetection({ checkpoint: 'T+1', force: true, limit: 100 }); setNotice('检测批次已完成'); } catch (error) { setNotice(error instanceof Error ? error.message : String(error)); } finally { setBusy(false); } };
  return <div className="geo-tab-content">
    <div className="geo-section-intro"><div><h2>检测批次</h2><p>运行检测批次，并从结果中查看可追溯的曝光证据。</p></div><Button tone="primary" onClick={() => void run()} disabled={busy}><Play size={15} />{busy ? '检测中…' : '运行检测'}</Button></div>
    {notice && <div className="geo-inline-success">{notice}</div>}
    <div className="geo-metric-grid geo-metric-grid-compact"><Metric label="平均曝光" value={`${Math.round(metrics.exposure * 100)}%`} tone="blue" /><Metric label="平均提及" value={`${Math.round(metrics.mention * 100)}%`} tone="good" /><Metric label="检测结果" value={results.length} detail={`${tasks.length} 个检测任务`} /><Metric label="检测批次" value={sessions.length} tone="warn" /></div>
    <div className="geo-detection-visual"><div className="geo-detection-visual-title"><Activity size={17} /><strong>本批次健康度</strong><span>{metrics.successful} 通过 · {metrics.failed} 异常 · {metrics.pending} 待确认</span></div><div className="geo-detection-health-track"><span className="geo-health-success" style={{ width: `${results.length ? (metrics.successful / results.length) * 100 : 0}%` }} /><span className="geo-health-pending" style={{ width: `${results.length ? (metrics.pending / results.length) * 100 : 0}%` }} /><span className="geo-health-failed" style={{ width: `${results.length ? (metrics.failed / results.length) * 100 : 0}%` }} /></div><div className="geo-detection-legend"><span><CircleCheck size={13} />通过 {metrics.successful}</span><span><CircleAlert size={13} />待确认 {metrics.pending}</span><span><CircleX size={13} />异常 {metrics.failed}</span></div></div>
    <Panel title="检测结果"><div className="geo-detection-layout"><div className="geo-table-wrap"><table className="geo-table"><thead><tr><th>关键词</th><th>平台</th><th>批次</th><th>状态</th><th>问题</th><th>曝光</th><th></th></tr></thead><tbody>{results.length ? results.map((item: any) => { const keyword = String(item.keyword ?? keywordById.get(String(item.keyword_id)) ?? '—'); const problem = problemText(item); return <tr key={String(item.detection_result_id)} className={selected?.detection_result_id === item.detection_result_id ? 'selected' : ''}><td><strong>{keyword}</strong></td><td>{String(item.platform ?? '—')}</td><td className="geo-muted">{String(item.detection_batch ?? '—')}</td><td><Status value={item.judgement ?? item.status} /></td><td className={`geo-cell-problem ${problem ? 'geo-error-text' : 'geo-muted'}`}>{problem || '—'}</td><td>{item.exposure_score == null ? '—' : `${Math.round(Number(item.exposure_score) * 100)}%`}</td><td><button className="geo-inline-button" onClick={() => setSelected({ ...item, keyword })}><Eye size={14} />证据</button></td></tr>; }) : <tr><td colSpan={7}><EmptyState icon={<ShieldCheck size={20} />} title="还没有检测结果" body={tasks.length ? '运行检测以建立当前项目的曝光证据。' : '先运行本地流水线生成检测任务。'} /></td></tr>}</tbody></table></div>{selected && <div className="geo-evidence-panel"><div className="geo-evidence-head"><div><span className="geo-eyebrow">证据详情</span><h3>{String(selected.keyword ?? '检测结果')}</h3></div><button className="geo-icon-button" onClick={() => setSelected(null)} aria-label="关闭">×</button></div><dl className="geo-detail-list"><div><dt>平台</dt><dd>{String(selected.platform ?? '—')}</dd></div><div><dt>判定</dt><dd><Status value={selected.judgement ?? selected.status} /></dd></div><div><dt>问题</dt><dd className={problemText(selected) ? 'geo-error-text' : ''}>{problemText(selected) || '未发现结构化异常'}</dd></div><div><dt>曝光分</dt><dd>{selected.exposure_score == null ? '—' : `${Math.round(Number(selected.exposure_score) * 100)}%`}</dd></div><div><dt>提及分</dt><dd>{selected.mention_score == null ? '—' : `${Math.round(Number(selected.mention_score) * 100)}%`}</dd></div><div><dt>排名</dt><dd>{selected.ranking_position ?? '—'}</dd></div><div><dt>证据模式</dt><dd>{String(selected.evidence_mode ?? '—')}</dd></div><div><dt>回答摘要</dt><dd>{String(selected.response_summary ?? '暂无摘要')}</dd></div><div><dt>来源引用</dt><dd>{String(selected.source_quote ?? '—')}</dd></div><div><dt>来源链接</dt><dd>{selected.source_url ? <a className="geo-inline-link" href={String(selected.source_url)} target="_blank" rel="noreferrer">打开来源 <ExternalLink size={13} /></a> : '—'}</dd></div><div><dt>分享链接</dt><dd>{selected.share_url ? <a className="geo-inline-link" href={String(selected.share_url)} target="_blank" rel="noreferrer">打开分享页 <ExternalLink size={13} /></a> : '—'}</dd></div><div><dt>截图证据</dt><dd>{selected.screenshot_path ? <code className="geo-evidence-code">{String(selected.screenshot_path)}</code> : '—'}</dd></div><div><dt>回答 HTML</dt><dd>{selected.reply_html ? <details><summary>展开原始 HTML</summary><pre className="geo-evidence-code">{String(selected.reply_html)}</pre></details> : '—'}</dd></div></dl></div>}</div></Panel>
  </div>;
};

export default DetectionTab;
