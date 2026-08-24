import { useEffect, type FC } from "react";
import { ArrowLeft, Boxes, FileText, Gauge, GitBranch } from "lucide-react";
import { Link, NavLink, useLocation, useParams } from "react-router-dom";
import { useWorkspaceStore } from "../store/useWorkspaceStore";
import { ErrorBanner, LoadingLine, Status } from "../components/Ui";
import StrategyTab from "./tabs/StrategyTab";
import PipelineTab from "./tabs/PipelineTab";
import DetectionTab from "./tabs/DetectionTab";
import DeliveryTab from "./tabs/DeliveryTab";

const tabs = [
  { key: "strategy", label: "策略概览", icon: Boxes },
  { key: "pipeline", label: "内容编排", icon: GitBranch },
  { key: "detection", label: "检测监控", icon: Gauge },
  { key: "delivery", label: "交付门禁", icon: FileText },
]; 

const CompanyDetailPage: FC = () => {
  const { projectId = "" } = useParams();
  const location = useLocation();
  const { snapshot, projectLoading, projectError, dbPath, loadCompany } =
    useWorkspaceStore();
  useEffect(() => {
    if (projectId) void loadCompany(projectId);
  }, [projectId, dbPath, loadCompany]);
  const project = snapshot?.project ?? {};
  const company = snapshot?.company ?? {};
  const currentTab = tabs.some((tab) =>
    location.pathname.endsWith(`/${tab.key}`),
  )
    ? tabs.find((tab) => location.pathname.endsWith(`/${tab.key}`))!.key
    : "strategy";
  const name = String(
    company.company_name ?? project.customer_name ?? "公司工作区",
  );
  const rawBrand = String(
    project.brand_name ?? company.brand_name ?? "",
  ).trim();
  const brand = rawBrand && rawBrand !== name ? rawBrand : "未命名品牌";
  if (projectLoading && !snapshot)
    return <LoadingLine label="正在加载公司工作区" />;
  return (
    <div className="geo-page geo-company-detail">
      <div className="geo-detail-header">
        <div>
          <Link className="geo-back-link" to="/companies">
            <ArrowLeft size={15} />
            返回
          </Link>
          <div className="geo-detail-title">
            <div className="geo-company-avatar">{name.slice(0, 1)}</div>
            <div>
              <span className="geo-eyebrow">{brand}</span>
              <h1>{name}</h1>
              <p>
                {String(
                  project.product_or_service ??
                    company.product_name ??
                    "产品 / 服务尚未补充",
                )}
              </p>
            </div>
          </div>
        </div>
        <div className="geo-detail-meta">
          <Status value={project.delivery_status ?? project.status} />
          {project.end_date && (
            <span>到期 {String(project.end_date).slice(0, 10)}</span>
          )}
        </div>
      </div>
      <nav className="geo-tabs" aria-label="公司导航">
        <div>
          {tabs.map(({ key, label, icon: Icon }) => (
            <NavLink
              key={key}
              to={`/companies/${projectId}/${key}`}
              className={({ isActive }) =>
                `geo-tab ${isActive || (key === "strategy" && currentTab === "strategy" && location.pathname.endsWith(projectId)) ? "active" : ""}`
              }
            >
              <Icon size={16} />
              {label}
            </NavLink>
          ))}
        </div>
      </nav>
      <ErrorBanner
        message={projectError}
        onRetry={() => void loadCompany(projectId)}
      />
      {currentTab === "strategy" && <StrategyTab />}
      {currentTab === "pipeline" && <PipelineTab />}
      {currentTab === "detection" && <DetectionTab />}
      {currentTab === "delivery" && <DeliveryTab />}
    </div>
  );
};

export default CompanyDetailPage;
