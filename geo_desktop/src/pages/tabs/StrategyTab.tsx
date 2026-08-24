import { useEffect, useMemo, useState, type FC } from "react";
import { Check, Pencil, Save, ShieldAlert, X } from "lucide-react";
import { useWorkspaceStore } from "../../store/useWorkspaceStore";
import { Button, Metric, Panel } from "../../components/Ui";

type Form = {
  company_name: string;
  brand_name: string;
  product_or_service: string;
  company_entity: string;
  website: string;
  contact_name: string;
  contact_phone: string;
  regions: string;
  core_keywords: string;
  notes: string;
};
type Row = Record<string, any>;

const listText = (value: unknown) => {
  if (Array.isArray(value)) return value.map(String).filter(Boolean);
  if (typeof value !== "string") return [];
  try {
    const parsed = JSON.parse(value);
    return Array.isArray(parsed) ? parsed.map(String).filter(Boolean) : [];
  } catch {
    return value
      .split(/[,，\n]/)
      .map((item) => item.trim())
      .filter(Boolean);
  }
};

const platformId = (item: Row) =>
  String(item.platform_id ?? item.platform_key ?? item.platform_name ?? "");

const StrategyTab: FC = () => {
  const { snapshot, companyWorkspace, settings, loadSettings, saveKnowledge } =
    useWorkspaceStore();
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [factsText, setFactsText] = useState("");
  const [selectedPlatforms, setSelectedPlatforms] = useState<string[]>([]);
  const [editingSection, setEditingSection] = useState<
    "company" | "knowledge" | "platforms" | null
  >(null);
  const company = companyWorkspace?.company ?? snapshot?.company ?? {};
  const project = companyWorkspace?.project ?? snapshot?.project ?? {};
  const profiles = (companyWorkspace?.profiles ?? []) as Row[];
  const facts = (companyWorkspace?.brand_facts ??
    snapshot?.brand_facts ??
    []) as Row[];
  const keywords = ((companyWorkspace?.keywords ??
    snapshot?.keywords ??
    []) as Row[]).filter((item) => item.status !== '已移除');
  const competitors = (companyWorkspace?.competitors ?? []) as Row[];
  const metrics = companyWorkspace?.metrics ?? {};
  const currentRisks = (companyWorkspace?.operations?.current_risks ??
    []) as any[];
  const detectionPlatforms = useMemo(() => {
    const data = (settings?.settings ?? settings ?? {}) as Row;
    return ((data.detection_platforms ?? []) as Row[]).filter(
      (item) => item.enabled !== false,
    );
  }, [settings]);
  const [form, setForm] = useState<Form>({
    company_name: "",
    brand_name: "",
    product_or_service: "",
    company_entity: "",
    website: "",
    contact_name: "",
    contact_phone: "",
    regions: "",
    core_keywords: "",
    notes: "",
  });

  useEffect(() => {
    if (!settings) void loadSettings();
  }, [loadSettings, settings]);
  useEffect(() => {
    setForm({
      company_name: String(company.company_name ?? project.customer_name ?? ""),
      brand_name: String(company.brand_name ?? project.brand_name ?? ""),
      product_or_service: String(
        project.product_or_service ?? company.product_name ?? "",
      ),
      company_entity: String(
        project.company_entity ?? company.company_name ?? "",
      ),
      website: String(
        company.website ?? project.website ?? profiles[0]?.website ?? "",
      ),
      contact_name: String(
        profiles[0]?.contact_name ?? project.contact_name ?? "",
      ),
      contact_phone: String(
        profiles[0]?.contact_phone ?? project.contact_phone ?? "",
      ),
      regions: listText(profiles[0]?.regions ?? project.regions_json).join(
        ", ",
      ),
      core_keywords: keywords
        .map((item) => String(item.keyword ?? ""))
        .filter(Boolean)
        .join(", "),
      notes: String(profiles[0]?.notes ?? project.notes ?? ""),
    });
    setFactsText(
      facts
        .map((item) => String(item.statement ?? ""))
        .filter(Boolean)
        .join("\n"),
    );
    setSelectedPlatforms(
      listText(project.target_platforms_json ?? project.target_platforms),
    );
    // The form is intentionally reset only when the loaded project changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project.project_id]);

  const update = (key: keyof Form, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));
  const togglePlatform = (id: string) =>
    setSelectedPlatforms((current) =>
      current.includes(id)
        ? current.filter((item) => item !== id)
        : [...current, id],
    );
  const basePlatforms = detectionPlatforms.map((item) => ({
    id: platformId(item),
    name: String(item.platform_name ?? item.platform_id),
  }));
  const activePlatformIds = new Set(
    selectedPlatforms.map((value) => {
      const match = basePlatforms.find(
        (item) => item.id === value || item.name === value,
      );
      return match?.id ?? value;
    }),
  );
  const normalizedPlatforms = [...basePlatforms].sort(
    (left, right) =>
      Number(activePlatformIds.has(right.id)) -
      Number(activePlatformIds.has(left.id)),
  );
  const editingPlatforms = editingSection === "platforms";
  const coreKeywordValues = form.core_keywords
    .split(/[,，\n]/)
    .map((item) => item.trim())
    .filter(Boolean);
  const removeCoreKeyword = (value: string) =>
    update(
      "core_keywords",
      coreKeywordValues.filter((item) => item !== value).join(", "),
    );
  const panelAction = (section: "company" | "knowledge" | "platforms") =>
    editingSection === section ? (
      <div className="geo-panel-action">
        <Button onClick={() => setEditingSection(null)}>
          <X size={14} />
          取消
        </Button>
        <Button tone="primary" onClick={() => void save()} disabled={saving}>
          <Save size={14} />
          {saving ? "保存中…" : "保存"}
        </Button>
      </div>
    ) : (
      <Button onClick={() => setEditingSection(section)}>
        <Pencil size={14} />
        编辑
      </Button>
    );

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      await saveKnowledge({
        company: {
          ...form,
          regions: form.regions
            .split(/[,，\n]/)
            .map((item) => item.trim())
            .filter(Boolean),
          core_keywords: form.core_keywords
            .split(/[,，\n]/)
            .map((item) => item.trim())
            .filter(Boolean),
          target_platforms: Array.from(activePlatformIds),
        },
        brand_facts: factsText
          .split(/\n/)
          .map((item) => item.trim())
          .filter(Boolean)
          .map((statement, index) => ({
            fact_id: facts[index]?.fact_id,
            fact_type: facts[index]?.fact_type ?? "品牌事实",
            statement,
            source: facts[index]?.source ?? "公司档案",
            priority: index + 1,
          })),
        competitors,
      });
      setMessage("公司档案已保存");
    } catch {
      setMessage("保存失败，请查看页面顶部错误信息");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="geo-tab-content geo-strategy-content"
      data-editing-section={editingSection ?? undefined}
    >
      {message && <div className="geo-inline-success">{message}</div>}
      <div className="geo-metric-grid geo-metric-grid-compact geo-strategy-metrics">
        <Metric
          label="整体曝光"
          value={`${Math.round(Number(metrics.overall_visibility ?? 0) * 100)}%`}
          tone="blue"
        />
        <Metric
          label="关键词达标"
          value={`${metrics.met_keywords ?? 0} / ${metrics.total_keywords ?? keywords.length}`}
          tone="good"
        />
        <Metric label="策略事实" value={facts.length} tone="blue" />
        <Metric
          label="风险项"
          value={currentRisks.length}
          tone={currentRisks.length ? "warn" : "good"}
        />
      </div>
      <div className="geo-grid-2 geo-strategy-grid geo-strategy-primary-grid">
        <Panel title="公司信息" action={panelAction("company")}>
          {editingSection === "company" ? (
            <div className="geo-form-grid">
              <label>
                公司全称
                <input
                  value={form.company_name}
                  onChange={(event) =>
                    update("company_name", event.target.value)
                  }
                />
              </label>
              <label>
                品牌名称
                <input
                  value={form.brand_name}
                  onChange={(event) => update("brand_name", event.target.value)}
                />
              </label>
              <label>
                产品 / 服务
                <input
                  value={form.product_or_service}
                  onChange={(event) =>
                    update("product_or_service", event.target.value)
                  }
                />
              </label>
              <label>
                公司主体
                <input
                  value={form.company_entity}
                  onChange={(event) =>
                    update("company_entity", event.target.value)
                  }
                />
              </label>
              <label>
                官网
                <input
                  value={form.website}
                  onChange={(event) => update("website", event.target.value)}
                />
              </label>
              <label>
                重点地域
                <input
                  value={form.regions}
                  onChange={(event) => update("regions", event.target.value)}
                />
              </label>
              <label>
                联系人
                <input
                  value={form.contact_name}
                  onChange={(event) =>
                    update("contact_name", event.target.value)
                  }
                />
              </label>
              <label>
                联系电话
                <input
                  value={form.contact_phone}
                  onChange={(event) =>
                    update("contact_phone", event.target.value)
                  }
                />
              </label>
              <label className="geo-form-span-2">
                备注
                <textarea
                  rows={3}
                  value={form.notes}
                  onChange={(event) => update("notes", event.target.value)}
                />
              </label>
            </div>
          ) : (
            <div className="geo-readonly-grid">
              {[
                ["公司全称", form.company_name],
                ["品牌名称", form.brand_name],
                ["产品 / 服务", form.product_or_service],
                ["公司主体", form.company_entity],
                ["官网", form.website],
                ["重点地域", form.regions],
                ["联系人", form.contact_name],
                ["联系电话", form.contact_phone],
                ["备注", form.notes],
              ].map(([label, value]) => (
                <div
                  className={`geo-readonly-field ${label === "备注" ? "geo-readonly-field-wide" : ""}`}
                  key={String(label)}
                >
                  <span>{label}</span>
                  <strong>{String(value || "—")}</strong>
                </div>
              ))}
            </div>
          )}
        </Panel>
        <Panel title="边界">
          <div className="geo-risk-box">
            <ShieldAlert size={18} />
            <div>
              <strong>当前风险</strong>
              {currentRisks.length ? (
                currentRisks.map((item) => (
                  <span key={String(item)}>{String(item)}</span>
                ))
              ) : (
                <span>暂无风险项</span>
              )}
            </div>
          </div>
          <div className="geo-list-block">
            <span className="geo-list-label">竞品</span>
            {competitors.length ? (
              competitors.map((item) => (
                <div className="geo-list-row" key={String(item.competitor_id)}>
                  <strong>{String(item.name)}</strong>
                  <span>{String(item.relationship ?? "竞品")}</span>
                </div>
              ))
            ) : (
              <span className="geo-muted">暂无竞品</span>
            )}
          </div>
        </Panel>
      </div>
      <div className="geo-grid-2 geo-strategy-grid">
        <Panel title="品牌事实与核心词" action={panelAction("knowledge")}>
          <div className="geo-knowledge-grid">
            <div>
              {editingSection === "knowledge" ? (
                <label className="geo-list-label">
                  品牌事实
                  <textarea
                    className="geo-keyword-editor"
                    rows={10}
                    value={factsText}
                    onChange={(event) => setFactsText(event.target.value)}
                    placeholder="每行一条"
                  />
                </label>
              ) : (
                <div className="geo-list-block">
                  <span className="geo-list-label">品牌事实</span>
                  {factsText ? (
                    factsText
                      .split("\n")
                      .filter(Boolean)
                  .map((item, index) => (
                    <div className="geo-list-row" key={`${index}-${item}`}>
                          <strong>{item}</strong>
                        </div>
                      ))
                  ) : (
                    <span className="geo-muted">暂无品牌事实</span>
                  )}
                </div>
              )}
            </div>
            <div>
              <span className="geo-list-label">核心词</span>
              {editingSection === "knowledge" && (
                <input
                  className="geo-keyword-editor"
                  value={form.core_keywords}
                  onChange={(event) =>
                    update("core_keywords", event.target.value)
                  }
                  placeholder="输入后按逗号分隔"
                />
              )}
              {coreKeywordValues.length ? (
                <div className="geo-chip-list">
                  {coreKeywordValues.map((item) => (
                    <span key={item}>
                      {item}
                      {editingSection === "knowledge" && (
                        <button
                          type="button"
                          className="geo-chip-remove"
                          aria-label={`删除${item}`}
                          onClick={() => removeCoreKeyword(item)}
                        >
                          <X size={11} />
                        </button>
                      )}
                    </span>
                  ))}
                </div>
              ) : (
                <span className="geo-muted">暂无核心词</span>
              )}
            </div>
          </div>
        </Panel>
        <Panel title="检测平台" action={panelAction("platforms")}>
          <div className="geo-platform-pick-list">
            {normalizedPlatforms.length ? (
              normalizedPlatforms.map((item) => {
                const checked = activePlatformIds.has(item.id);
                const PlatformPick = editingPlatforms ? "label" : "div";
                return (
                  <PlatformPick
                    className={`geo-platform-pick ${checked ? "selected" : ""} ${editingPlatforms ? "" : "read-only"}`}
                    key={item.id}
                  >
                    {editingPlatforms && <>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => togglePlatform(item.id)}
                      />
                      <span className="geo-platform-check">
                        {checked && <Check size={13} />}
                      </span>
                    </>}
                    <span>
                      <strong>{item.name}</strong>
                      <small>
                        {detectionPlatforms.find(
                          (platform) => platformId(platform) === item.id,
                        )?.requires_login
                          ? "需要登录"
                          : "无需登录"}
                      </small>
                    </span>
                  </PlatformPick>
                );
              })
            ) : (
              <span className="geo-muted">请先在设置中启用检测平台</span>
            )}
          </div>
        </Panel>
      </div>
    </div>
  );
};

export default StrategyTab;
