import { useEffect, useMemo, useState, type FC } from "react";
import { Check, ChevronRight, Layers3, Play, Plus, Send, Trash2 } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useWorkspaceStore } from "../../store/useWorkspaceStore";
import {
  Button,
  EmptyState,
  ErrorBanner,
  Metric,
  Panel,
  Status,
} from "../../components/Ui";
import type { ArticleQueue, MediaAccount } from "../../types";

type Row = Record<string, any>;
const money = (value: number) => `¥${value.toFixed(2)}`;

const PipelineTab: FC = () => {
  const navigate = useNavigate();
  const {
    snapshot,
    companyWorkspace,
    settings,
    loadSettings,
    articleQueues,
    createQueue,
    runQueue,
    publishQueue,
    deleteQueue,
    projectError,
  } = useWorkspaceStore();
  const [selectedKeywords, setSelectedKeywords] = useState<string[]>([]);
  const [selectedTemplates, setSelectedTemplates] = useState<string[]>([]);
  const [selectedAccounts, setSelectedAccounts] = useState<string[]>([]);
  const [selectedCompetitors, setSelectedCompetitors] = useState<string[]>([]);
  const [selectedModel, setSelectedModel] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!settings) void loadSettings();
  }, [loadSettings, settings]);
  const data = settings?.settings ?? settings ?? {};
  const keywords = ((snapshot?.keywords ?? []) as Row[]).filter(
    (item) => item.status !== '已移除',
  );
  const templates = ((data.article_templates ?? []) as Row[]).filter(
    (item) => item.enabled !== false,
  );
  const accounts = ((data.media_accounts ?? []) as MediaAccount[]).filter(
    (item) => item.enabled !== false && item.platform_id,
  );
  const platformNames = new Map(
    ((data.media_platforms ?? []) as Row[]).map((item) => [
      String(item.platform_id),
      String(item.platform_name ?? item.platform_id),
    ]),
  );
  const competitors = (companyWorkspace?.competitors ?? []) as Row[];
  const modelOptions = ((data.ai_providers ?? []) as Row[])
    .filter(
      (item) => item.enabled !== false && item.provider_type !== "template",
    )
    .map((item) => ({
      id: String(item.provider_id),
      name: String(item.model_name || item.provider_name || item.provider_id),
      detail: String(item.provider_name || item.provider_type || ""),
    }));

  useEffect(() => {
    if (!selectedKeywords.length && keywords.length)
      setSelectedKeywords([String(keywords[0].keyword_id)]);
    if (!selectedTemplates.length && templates.length)
      setSelectedTemplates([String(templates[0].template_id)]);
    if (!selectedAccounts.length && accounts.length)
      setSelectedAccounts([String(accounts[0].account_id)]);
  }, [
    accounts,
    keywords,
    selectedAccounts.length,
    selectedKeywords.length,
    selectedTemplates.length,
    templates,
  ]);
  useEffect(() => {
    if (!selectedModel && modelOptions.length)
      setSelectedModel(modelOptions[0].id);
  }, [modelOptions, selectedModel]);

  const selectedAccountRows = accounts.filter((item) =>
    selectedAccounts.includes(String(item.account_id)),
  );
  const accountOptions = accounts.map((item) => ({
    id: String(item.account_id),
    name:
      platformNames.get(String(item.platform_id)) ??
      String(item.platform_name ?? item.platform_id),
    detail: `${String(item.account_name ?? "默认账号")} · ${item.price_known ? money(Number(item.price ?? 0)) : "待配置价格"}`,
  }));
  const combinationCount =
    selectedKeywords.length *
    selectedTemplates.length *
    selectedAccounts.length;
  const totalPrice =
    selectedKeywords.length *
    selectedTemplates.length *
    selectedAccountRows.reduce((sum, item) => sum + Number(item.price ?? 0), 0);
  const activeQueues = articleQueues.filter(
    (item) => !/已完成|失败|删除/.test(String(item.status ?? "")),
  );
  const toggle = (
    list: string[],
    value: string,
    setter: (next: string[]) => void,
  ) =>
    setter(
      list.includes(value)
        ? list.filter((item) => item !== value)
        : [...list, value],
    );
  const run = async (queue: ArticleQueue) => {
    setBusy(`run-${queue.queue_id}`);
    setNotice(null);
    try {
      await runQueue(queue.queue_id);
      setNotice("队列已运行");
    } catch {
      /* store exposes the actionable error banner */
    } finally {
      setBusy(null);
    }
  };
  const publish = async (queue: ArticleQueue) => {
    setBusy(`publish-${queue.queue_id}`);
    setNotice(null);
    try {
      const result = await publishQueue(queue.queue_id);
      const published = result.published_count ?? 0;
      const blocked = result.publish_pending_count ?? 0;
      setNotice(blocked ? `已完成 ${published} 条，仍有 ${blocked} 条等待发布门禁处理` : `队列已发布 ${published} 条`);
    } catch {
      /* store exposes the actionable error banner */
    } finally {
      setBusy(null);
    }
  };
  const remove = async (queue: ArticleQueue) => {
    if (!window.confirm("删除整个队列及其已生成任务？")) return;
    setBusy(`delete-${queue.queue_id}`);
    try {
      await deleteQueue(queue.queue_id);
    } catch {
      /* store exposes the actionable error banner */
    } finally {
      setBusy(null);
    }
  };
  const create = async () => {
    if (!combinationCount) {
      setNotice("至少选择一个关键词、模板和媒介账号");
      return;
    }
    setBusy("create");
    setNotice(null);
    try {
      const queue = await createQueue({
        keyword_ids: selectedKeywords,
        template_ids: selectedTemplates,
        media_account_ids: selectedAccounts,
        competitor_ids: selectedCompetitors,
        generation_provider_id: selectedModel,
        generation_model_name:
          modelOptions.find((item) => item.id === selectedModel)?.name ?? "",
      });
      navigate(`/companies/${queue.project_id}/queues/${queue.queue_id}`);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(null);
    }
  };
  const queueStatus = useMemo(
    () => ({
      total: articleQueues.length,
      running: articleQueues.filter((item) => item.status === "运行中").length,
      pending: activeQueues.length,
    }),
    [activeQueues.length, articleQueues],
  );

  return (
    <div className="geo-tab-content geo-pipeline-tab">
      <div className="geo-section-intro">
        <div>
          <h2>内容队列</h2>
          <p className="geo-quiet-copy">
            选择组合，保存后在队列详情中生成文章。
          </p>
        </div>
        <Button
          tone="primary"
          onClick={() => void create()}
          disabled={busy !== null || !combinationCount}
        >
          <Plus size={15} />
          {busy === "create" ? "保存中…" : "保存队列"}
        </Button>
      </div>
      <ErrorBanner message={projectError} />
      {notice && <div className="geo-inline-success">{notice}</div>}
      <div className="geo-metric-grid geo-metric-grid-compact">
        <Metric label="队列" value={queueStatus.total} tone="blue" />
        <Metric label="待处理" value={queueStatus.pending} tone="warn" />
        <Metric label="运行中" value={queueStatus.running} tone="good" />
        <Metric
          label="本次组合"
          value={combinationCount}
          detail="每个组合 1 篇"
          tone="blue"
        />
      </div>

      <Panel
        title="队列编排"
        action={
          <span className="geo-combination-total">
            {combinationCount} 个组合 · {combinationCount} 篇 ·{" "}
            {money(totalPrice)}
          </span>
        }
      >
        <div className="geo-builder-grid">
          <ChoiceGroup
            title="关键词"
            count={selectedKeywords.length}
            items={keywords.map((item) => ({
              id: String(item.keyword_id),
              name: String(item.keyword ?? "未命名"),
              detail: String(item.keyword_type ?? "核心词"),
            }))}
            selected={selectedKeywords}
            onToggle={(id) => toggle(selectedKeywords, id, setSelectedKeywords)}
          />
          <ChoiceGroup
            title="模板"
            count={selectedTemplates.length}
            items={templates.map((item) => ({
              id: String(item.template_id),
              name: String(item.template_name),
              detail: String(item.keyword_type ?? item.tone ?? ""),
            }))}
            selected={selectedTemplates}
            onToggle={(id) =>
              toggle(selectedTemplates, id, setSelectedTemplates)
            }
          />
          <ChoiceGroup
            title="发文媒介"
            count={selectedAccounts.length}
            items={accountOptions}
            selected={selectedAccounts}
            onToggle={(id) => toggle(selectedAccounts, id, setSelectedAccounts)}
          />
        </div>
        {competitors.length > 0 && (
          <div className="geo-builder-context">
            <div>
              <strong>模板竞品上下文</strong>
              <span>只改变文章内容，不增加组合数量。</span>
            </div>
            <div className="geo-choice-row">
              {competitors.map((item) => {
                const id = String(item.competitor_id ?? item.name);
                return (
                  <button
                    type="button"
                    key={id}
                    aria-pressed={selectedCompetitors.includes(id)}
                    className={`geo-choice-chip ${selectedCompetitors.includes(id) ? "selected" : ""}`}
                    onClick={() =>
                      toggle(selectedCompetitors, id, setSelectedCompetitors)
                    }
                  >
                    <Check size={13} />
                    {String(item.name ?? "竞品")}
                    <small>{String(item.relationship ?? "竞品")}</small>
                  </button>
                );
              })}
            </div>
          </div>
        )}
        <div className="geo-builder-footer">
          <div>
            <span>关键词 × 模板 × 媒介账号</span>
            <strong>
              {selectedKeywords.length} × {selectedTemplates.length} ×{" "}
              {selectedAccounts.length} = {combinationCount} 篇
            </strong>
          </div>
          <div className="geo-price-breakdown geo-price-breakdown-compact">
            {selectedAccountRows.map((item) => (
              <span key={String(item.account_id)}>
                <strong>
                  {platformNames.get(String(item.platform_id)) ??
                    String(item.platform_name ?? item.platform_id)}
                </strong>
                {item.price_known
                  ? money(
                      selectedKeywords.length *
                        selectedTemplates.length *
                        Number(item.price ?? 0),
                    )
                  : "待配置价格"}
              </span>
            ))}
          </div>
          <label className="geo-model-picker">
            <span>生成模型 / Agent</span>
            <select
              value={selectedModel}
              onChange={(event) => setSelectedModel(event.target.value)}
            >
              <option value="">请选择</option>
              {modelOptions.map((item) => (
                <option value={item.id} key={item.id}>
                  {item.name}
                  {item.detail ? ` · ${item.detail}` : ""}
                </option>
              ))}
            </select>
          </label>
          <span className="geo-spacer" />
          <Button
            tone="primary"
            onClick={() => void create()}
            disabled={busy !== null || !combinationCount || !selectedModel}
          >
            <Layers3 size={14} />
            生成队列
          </Button>
        </div>
      </Panel>

      <Panel
        title="已保存队列"
        action={<span className="geo-muted">按创建时间倒序</span>}
      >
        {articleQueues.length === 0 ? (
          <EmptyState
            icon={<Layers3 size={20} />}
            title="还没有队列"
            body="从上方选择关键词、模板和媒介账号。"
          />
        ) : (
          <div className="geo-table-wrap">
            <table className="geo-table">
              <thead>
                <tr>
                  <th>队列</th>
                  <th>文章</th>
                  <th>媒介小计</th>
                  <th>已完成</th>
                  <th>状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {articleQueues.map((queue) => (
                  <tr key={queue.queue_id}>
                    <td>
                      <Link
                        className="geo-row-link"
                        to={`/companies/${queue.project_id}/queues/${queue.queue_id}`}
                      >
                        <strong>{queue.queue_name}</strong>
                        <span>{queue.media_names?.join("、") || "—"}</span>
                      </Link>
                    </td>
                    <td>{queue.article_total} 篇</td>
                    <td>{money(queue.total_price)}</td>
                    <td>
                      {queue.completed_count} / {queue.article_total}
                    </td>
                    <td>
                      <Status value={queue.status} />
                      {queue.status === "生成完成" && (
                        <span className="geo-cell-sub">发文：{queue.publish_status || "待发布"}</span>
                      )}
                    </td>
                    <td>
                      <div className="geo-action-group">
                        <Link
                          className="geo-inline-link"
                          to={`/companies/${queue.project_id}/queues/${queue.queue_id}`}
                        >
                          详情 <ChevronRight size={14} />
                        </Link>
                        {queue.status !== "运行中" && queue.status !== "生成完成" && (
                          <Button
                            onClick={() => void run(queue)}
                            disabled={busy !== null}
                          >
                            <Play size={13} />
                            {busy === `run-${queue.queue_id}`
                              ? "生成中…"
                              : "生成"}
                          </Button>
                        )}
                        {queue.status === "生成完成" && queue.publish_status !== "已发布" && (
                          <Button
                            tone="primary"
                            onClick={() => void publish(queue)}
                            disabled={busy !== null}
                          >
                            <Send size={13} />
                            {busy === `publish-${queue.queue_id}` ? "发布中…" : "发布"}
                          </Button>
                        )}
                        {!queue.status.includes("运行") && (
                          <button
                            className="geo-icon-button geo-danger-icon"
                            title="删除队列"
                            aria-label="删除队列"
                            onClick={() => void remove(queue)}
                            disabled={busy !== null}
                          >
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
};

const ChoiceGroup: FC<{
  title: string;
  count: number;
  items: Array<{ id: string; name: string; detail: string }>;
  allItems?: Array<{ id: string; name: string; detail: string }>;
  selected: string[];
  onToggle: (id: string) => void;
}> = ({ title, count, items, allItems, selected, onToggle }) => {
  const options = allItems ?? items;
  return (
    <div className="geo-choice-group">
      <div className="geo-choice-head">
        <strong>{title}</strong>
        <span>{count} 已选</span>
      </div>
      <div className="geo-choice-list">
        {options.map((item) => (
          <button
            type="button"
            key={item.id}
            aria-pressed={selected.includes(item.id)}
            className={`geo-choice-option ${selected.includes(item.id) ? "selected" : ""}`}
            onClick={() => onToggle(item.id)}
          >
            <span className="geo-choice-check">
              {selected.includes(item.id) && <Check size={13} />}
            </span>
            <span>
              <strong>{item.name}</strong>
              <small>{item.detail}</small>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
};

export default PipelineTab;
