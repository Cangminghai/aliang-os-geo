import { useEffect, useMemo, useState, type FC } from "react";
import ReactMarkdown from "react-markdown";
import { Activity, AlertCircle, ArrowLeft, CheckCircle2, Clock3, ExternalLink, Eye, FileText, Play, Save, Send, Trash2, X } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { ArticleQueue, ArticleQueueItem } from "../types";
import {
  Button,
  ConfirmDialog,
  ErrorBanner,
  LoadingLine,
  Metric,
  Panel,
  Status,
} from "../components/Ui";
import { useWorkspaceStore } from "../store/useWorkspaceStore";

const money = (value: unknown) => `¥${Number(value ?? 0).toFixed(2)}`;

const stripMarkdownTitle = (value: string) =>
  value.replace(/^\s*#(?!#)[ \t]+[^\r\n]*(?:\r?\n){1,2}/, "").trim();

const splitMarkdownTitle = (value: string) => {
  const match = value.match(/^\s*#(?!#)[ \t]+([^\r\n]+)(?:\r?\n){1,2}/);
  return {
    title: match?.[1]?.trim() ?? "",
    body: match ? value.slice(match[0].length).trim() : value.trim(),
  };
};

const articleMarkdown = (item: Pick<ArticleQueueItem, "title" | "article_body">) => {
  const title = String(item.title || "文章预览").replace(/[\r\n]+/g, " ").trim();
  const body = stripMarkdownTitle(String(item.article_body || ""));
  return [title ? `# ${title}` : "", body].filter(Boolean).join("\n\n");
};

const QueueDetailPage: FC = () => {
  const { projectId = "", queueId = "" } = useParams();
  const navigate = useNavigate();
  const { dbPath } = useWorkspaceStore();
  const [queue, setQueue] = useState<ArticleQueue | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<"run" | "publish" | "delete" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [publishNotice, setPublishNotice] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [selectedArticle, setSelectedArticle] = useState<ArticleQueueItem | null>(null);
  const [articleDraft, setArticleDraft] = useState("");
  const [articleSaving, setArticleSaving] = useState(false);
  const [articleSaveError, setArticleSaveError] = useState<string | null>(null);

  const load = async () => {
    if (!queueId) return;
    setLoading(true);
    setError(null);
    try {
      const result = await api.articleQueue(queueId, {
        dbPath: dbPath || undefined,
      });
      setQueue(result.queue);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    void load();
  }, [queueId, dbPath]);
  useEffect(() => {
    if (queue?.status !== '运行中') return undefined;
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [queue?.status, queueId, dbPath]);

  const run = async () => {
    if (!queue) return;
    setBusy("run");
    setError(null);
    try {
      const result = await api.runArticleQueue({
        queue_id: queue.queue_id,
        project_id: projectId,
        db_path: dbPath || undefined,
        generation_provider_id: queue.generation_provider_id,
        template_only: false,
        draft_mode: "online",
      });
      setQueue(result.queue);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      await load();
    } finally {
      setBusy(null);
    }
  };
  const remove = async () => {
    if (!queue) return;
    setBusy("delete");
    setError(null);
    try {
      await api.deleteArticleQueue({
        queue_id: queue.queue_id,
        project_id: projectId,
        db_path: dbPath || undefined,
      });
      navigate(`/companies/${projectId}/pipeline`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(null);
    }
  };
  const publish = async () => {
    if (!queue) return;
    setBusy("publish");
    setError(null);
    setPublishNotice(null);
    try {
      const result = await api.publishArticleQueue({
        queue_id: queue.queue_id,
        project_id: projectId,
        db_path: dbPath || undefined,
      });
      setQueue(result.queue);
      const blocked = result.blocked ?? [];
      const published = result.queue.published_count ?? 0;
      if (blocked.length) {
        const firstBlocker = blocked[0]?.blockers?.[0]?.message;
        setPublishNotice(`已完成 ${published} 条；${blocked.length} 条未发布${firstBlocker ? `：${firstBlocker}` : "，请检查发布门禁"}`);
      } else {
        setPublishNotice(`队列已发布 ${published} 条`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      await load();
    } finally {
      setBusy(null);
    }
  };
  const openArticle = (item: ArticleQueueItem) => {
    setSelectedArticle(item);
    setArticleDraft(articleMarkdown(item));
    setArticleSaveError(null);
  };
  const saveArticle = async () => {
    if (!selectedArticle?.article_task_id || !articleDraft.trim()) return;
    setArticleSaving(true);
    setArticleSaveError(null);
    try {
      const result = await api.saveArticleContent({
        queue_id: queueId,
        article_task_id: selectedArticle.article_task_id,
        body_markdown: articleDraft,
        db_path: dbPath || undefined,
      });
      setQueue(result.queue);
      const saved = (result.queue.items ?? []).find((item) => item.queue_item_id === selectedArticle.queue_item_id);
      if (saved) {
        setSelectedArticle(saved);
        setArticleDraft(articleMarkdown(saved));
      }
    } catch (err) {
      setArticleSaveError(err instanceof Error ? err.message : String(err));
    } finally {
      setArticleSaving(false);
    }
  };

  const items = queue?.items ?? [];
  const generated = items.filter((item) => item.status === "生成完成").length;
  const failed = items.filter((item) => item.status === "失败").length;
  const finished = generated + failed;
  const articleTotal = queue?.article_total ?? 0;
  const queueStatus = queue?.status ?? "待运行";
  const progress = articleTotal ? Math.round((finished / articleTotal) * 100) : 0;
  const generating = items.filter((item) => item.status === "生成中").length;
  const reviewing = items.filter((item) => item.status === "质量检查").length;
  const qualityRows = items.filter((item) => Number(item.quality_score ?? 0) > 0 && item.quality_status && item.quality_status !== "未检测");
  const qualityPassed = qualityRows.filter((item) => item.quality_status === "通过").length;
  const averageQuality = qualityRows.length
    ? Math.round(qualityRows.reduce((sum, item) => sum + Number(item.quality_score ?? 0), 0) / qualityRows.length)
    : 0;
  const generationComplete = queueStatus === "生成完成";
  const publishReady = generationComplete && queue?.publish_status !== "已发布";
  const phase = queueStatus === "待运行"
    ? "等待启动"
    : queueStatus === "运行中"
      ? reviewing > 0
        ? `正在检查 ${reviewing} 篇文章质量`
        : generating > 0 ? `正在生成 ${generating} 篇文章` : "正在准备文章任务"
      : queueStatus === "生成完成"
        ? "全部文章生成完成"
        : queueStatus.includes("失败") ? "生成结束，存在失败任务" : queueStatus;
  const mediaSubtotals = useMemo(() => {
    const totals = new Map<
      string,
      { label: string; amount: number; known: boolean }
    >();
    items.forEach((item) => {
      const key = `${item.media_name} · ${item.account_name}`;
      const current = totals.get(key) ?? { label: key, amount: 0, known: true };
      current.amount += Number(item.unit_price ?? 0);
      current.known = current.known && Boolean(item.price_known);
      totals.set(key, current);
    });
    return Array.from(totals.values());
  }, [items]);
  if (loading && !queue) return <LoadingLine label="正在读取队列" />;
  if (!queue)
    return (
      <div className="geo-page">
        <ErrorBanner
          message={error ?? "队列不存在"}
          onRetry={() => void load()}
        />
      </div>
    );
  return (
    <div className="geo-page geo-queue-detail">
      <div className="geo-detail-header">
        <div>
          <Link
            className="geo-back-link"
            to={`/companies/${projectId}/pipeline`}
          >
            <ArrowLeft size={15} />
            返回队列
          </Link>
          <div className="geo-detail-title">
            <div className="geo-queue-badge">Q{queue.sequence_no}</div>
            <div>
              <h1>{queue.queue_name}</h1>
              <p>
                {queue.created_at ?? "—"} ·{" "}
                {queue.media_names?.join("、") || "未选择媒介"}
              </p>
            </div>
          </div>
        </div>
        <div className="geo-action-group">
          {generationComplete ? (
            <Button
              tone="primary"
              onClick={() => void publish()}
              disabled={busy !== null || !publishReady}
            >
              <Send size={15} />
              {busy === "publish" ? "发布中…" : queue.publish_status?.includes("失败") ? "重试发布" : "发布队列"}
            </Button>
          ) : (
            <Button
              tone="primary"
              onClick={() => void run()}
              disabled={busy !== null || queue.status === "运行中"}
            >
              <Play size={15} />
              {busy === "run" ? "生成中…" : "生成队列"}
            </Button>
          )}
          <Button
            tone="danger"
            onClick={() => setConfirmDelete(true)}
            disabled={busy !== null || queue.status === "运行中"}
          >
            <Trash2 size={15} />
            删除
          </Button>
        </div>
      </div>
      {error && <ErrorBanner message={error} onRetry={() => void load()} />}
      {publishNotice && <div className="geo-inline-success"><AlertCircle size={14} />{publishNotice}</div>}
      <div className="geo-metric-grid geo-metric-grid-compact">
        <Metric label="文章总数" value={queue.article_total} tone="blue" />
        <Metric label="已生成" value={generated} tone="good" />
        <Metric label="失败" value={failed} tone={failed ? "bad" : "warn"} />
        <Metric label="媒介小计" value={money(queue.total_price)} tone="warn" />
      </div>
      <Panel title="生成进度" action={<Status value={queue.status} />} className="geo-queue-run-panel">
        <div className="geo-queue-run-summary">
          <div className="geo-queue-run-stage"><Activity size={18} /><div><span>当前阶段</span><strong>{phase}</strong></div></div>
          <div className="geo-queue-run-numbers"><span><strong>{finished}</strong> / {queue.article_total} 已处理</span><span>{generated} 成功</span><span className={failed ? "geo-error-text" : ""}>{failed} 失败</span></div>
        </div>
        <div className="geo-queue-progress"><div className="geo-queue-progress-head"><span>总进度</span><strong>{progress}%</strong></div><div className="geo-queue-progress-track" aria-label={`队列进度 ${progress}%`}><span style={{ width: `${progress}%` }} /></div></div>
        <div className="geo-queue-runtime-grid">
          <div className="geo-queue-steps">
            <div className={queue.status !== "待运行" ? "done" : "active"}><Clock3 size={15} /><span>任务已创建</span></div>
            <div className={generated || failed ? "done" : queue.status === "运行中" ? "active" : ""}><Activity size={15} /><span>模型生成</span></div>
            <div className={qualityRows.length ? "done" : reviewing > 0 || finished ? "active" : ""}><CheckCircle2 size={15} /><span>质量检查</span></div>
            <div className={queue.status === "生成完成" ? "done" : ""}><FileText size={15} /><span>结果写回</span></div>
          </div>
          <div className="geo-queue-console" aria-live="polite"><div><span>后台运行</span><small>{queue.updated_at ?? queue.created_at ?? "—"}</small></div><code>{`[queue] ${queue.queue_name}\n[model] ${queue.generation_model_name || "未指定"}\n[status] ${phase}\n[result] success=${generated} failed=${failed} total=${queue.article_total}`}</code></div>
        </div>
      </Panel>

      <Panel title="结果与质量" className="geo-queue-results-panel" action={<span className="geo-muted">{qualityRows.length ? `平均 ${averageQuality} 分 · ${qualityPassed}/${qualityRows.length} 通过` : "生成后自动显示"}</span>}>
        <div className="geo-queue-results">
          {items.map((item) => <div className="geo-queue-result-row" key={item.queue_item_id}><div className="geo-queue-result-index">{item.sort_order}</div><div className="geo-queue-result-main"><strong>{item.title || `${item.keyword} · ${item.template_name}`}</strong><span>{item.keyword} · {item.media_name} / {item.account_name}</span></div><Status value={item.status} /><div className="geo-queue-quality"><strong>{item.quality_score ? `${Math.round(item.quality_score)} 分` : "—"}</strong><span>{item.quality_status || "待检查"}</span></div><Button onClick={() => openArticle(item)} disabled={!item.article_body}><Eye size={14} />查看文章</Button></div>)}
        </div>
      </Panel>
      <Panel title="发布计划" action={<Status value={queue.publish_status || "未生成"} />}>
        <div className="geo-queue-combination-meta">
          <div className="geo-queue-combination-stat">
            <span>发布任务</span>
            <strong>{queue.publish_total ?? 0}</strong>
          </div>
          <div className="geo-queue-combination-stat">
            <span>已发布</span>
            <strong>{queue.published_count ?? 0}</strong>
          </div>
          <div className="geo-queue-combination-stat">
            <span>待发布</span>
            <strong>{queue.publish_pending_count ?? 0}</strong>
          </div>
          <div className="geo-queue-combination-stat">
            <span>发布失败</span>
            <strong>{queue.publish_failed_count ?? 0}</strong>
          </div>
        </div>
        <div className="geo-queue-context">
          <strong>生成模型 / Agent</strong>
          <span>{queue.generation_model_name || "未指定"}</span>
          <strong>组合范围</strong>
          <span>{queue.selection?.keyword_ids?.length ?? 0} 个关键词 × {queue.selection?.template_ids?.length ?? 0} 个模板 × {queue.selection?.media_account_ids?.length ?? 0} 个媒介账号</span>
        </div>
        <div className="geo-price-breakdown">
          {mediaSubtotals.map((item) => (
            <span key={item.label}>
              <strong>{item.label}</strong>
              {item.known ? money(item.amount) : "待配置价格"}
            </span>
          ))}
        </div>
        <div className="geo-table-wrap">
          <table className="geo-table">
            <thead>
              <tr>
                <th>#</th>
                <th>文章</th>
                <th>发文媒介</th>
                <th>价格</th>
                <th>发布状态</th>
                <th>发布时间</th>
                <th>链接</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const publishStatus = item.publish_status || (item.publish_task_id ? "待发布" : "未生成");
                const publishUrl = item.publish_task_url || item.publish_url;
                return (
                  <tr key={item.queue_item_id}>
                    <td className="geo-muted">{item.sort_order}</td>
                    <td className="geo-cell-wide">
                      <strong>{item.title || <span className="geo-muted">待生成</span>}</strong>
                      <span className="geo-cell-sub">{item.keyword} · {item.template_name}</span>
                    </td>
                    <td>
                      {item.media_name}
                      <span className="geo-cell-sub">{item.account_name}</span>
                    </td>
                    <td>{item.price_known ? money(item.unit_price) : <span className="geo-muted">待配置</span>}</td>
                    <td>
                      <Status value={publishStatus} />
                      {item.publish_failure_reason && <span className="geo-cell-sub geo-error-text">{item.publish_failure_reason}</span>}
                    </td>
                    <td className="geo-muted">{item.published_at || "—"}</td>
                    <td>
                      {publishUrl ? <a className="geo-inline-link" href={publishUrl} target="_blank" rel="noreferrer">打开链接 <ExternalLink size={13} /></a> : <span className="geo-muted">发布后生成</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>
      {confirmDelete && (
        <ConfirmDialog
          title="删除整个队列"
          body="这会删除队列及其已生成的文章、发布任务和回执，不能恢复。"
          confirmLabel="确认删除"
          tone="danger"
          onCancel={() => setConfirmDelete(false)}
          onConfirm={() => {
            setConfirmDelete(false);
            void remove();
          }}
        />
      )}
      {selectedArticle && (() => {
        const previewSource = articleDraft;
        const preview = splitMarkdownTitle(previewSource);
        const initialDraft = articleMarkdown(selectedArticle);
        const dirty = articleDraft !== initialDraft;
        return <div className="geo-modal-backdrop" role="presentation"><div className="geo-modal geo-article-viewer" role="dialog" aria-modal="true" aria-labelledby="geo-article-title"><div className="geo-modal-head"><div><span className="geo-eyebrow">{selectedArticle.keyword} · {selectedArticle.article_generation_model || queue.generation_model_name || "生成文章"}</span><h2 id="geo-article-title">{selectedArticle.title || "文章预览"}</h2></div><div className="geo-article-head-actions">{dirty && <Button onClick={() => setArticleDraft(initialDraft)} disabled={articleSaving}>撤销</Button>}{selectedArticle.publish_url && <a className="geo-button" href={selectedArticle.publish_url} target="_blank" rel="noreferrer">打开发布页 <ExternalLink size={13} /></a>}<Button tone="primary" onClick={() => void saveArticle()} disabled={!dirty || articleSaving || !articleDraft.trim()}><Save size={14} />{articleSaving ? "保存中…" : "保存正文"}</Button><button className="geo-icon-button" onClick={() => setSelectedArticle(null)} aria-label="关闭文章"><X size={18} /></button></div></div><div className="geo-article-viewer-meta"><Status value={selectedArticle.quality_status || "待检查"} /><span>{selectedArticle.quality_score ? `${Math.round(selectedArticle.quality_score)} 分` : "暂无评分"}</span><span>{selectedArticle.media_name} / {selectedArticle.account_name}</span>{dirty && <span className="geo-unsaved-dot">未保存</span>}</div><div className="geo-article-workspace"><section className="geo-article-pane geo-article-source"><div className="geo-article-pane-head"><strong>Markdown</strong><span>{articleDraft.length} 字符</span></div><textarea className="geo-article-editor" value={articleDraft} onChange={(event) => setArticleDraft(event.target.value)} spellCheck={false} aria-label="Markdown 原文编辑器" /></section><section className="geo-article-pane geo-article-preview"><div className="geo-article-pane-head"><strong>实时预览</strong><span>投稿视图</span></div><article className="geo-article-html">{preview.title && <ReactMarkdown>{"# " + preview.title}</ReactMarkdown>}{selectedArticle.article_summary && <p className="geo-article-lead">{selectedArticle.article_summary}</p>}<ReactMarkdown>{preview.body}</ReactMarkdown></article></section></div>{articleSaveError && <div className="geo-article-save-error">{articleSaveError}</div>}</div></div>;
      })()}
    </div>
  );
};

export default QueueDetailPage;
