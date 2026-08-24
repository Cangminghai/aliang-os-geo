import { useEffect, useState, type FC } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { Building2, Command as CommandIcon, LayoutDashboard, Plus, RefreshCw, Settings2, Wifi } from 'lucide-react';
import { useWorkspaceStore } from '../store/useWorkspaceStore';
import { Button, ErrorBanner, IconButton } from '../components/Ui';

const navItems = [
  { to: '/overview', label: '总览', icon: LayoutDashboard },
  { to: '/companies', label: '公司', icon: Building2 },
  { to: '/settings', label: '设置', icon: Settings2 },
];

const MainLayout: FC = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const { apiReady, error, loadOverview, checkApiHealth, setDbPath } = useWorkspaceStore();
  const [commandOpen, setCommandOpen] = useState(false);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const modifier = event.ctrlKey || event.metaKey;
      if (modifier && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setCommandOpen(true);
      } else if (modifier && event.key.toLowerCase() === 'n') {
        event.preventDefault();
        navigate('/companies?new=1');
      } else if (event.key === 'Escape') {
        setCommandOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [navigate]);

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;
    const connect = async () => {
      const ok = await checkApiHealth();
      if (stopped) return;
      if (ok) void loadOverview();
      else timer = window.setTimeout(connect, 1000);
    };
    void connect();
    return () => { stopped = true; if (timer) window.clearTimeout(timer); };
  }, [checkApiHealth, loadOverview]);

  if (!apiReady) {
    return <div className="geo-api-gate"><div className="geo-brand-mark">阿</div><h1>阿良OS-GEO</h1><p>等待本地核心 API 连接。阿良OS-GEO 不会使用演示数据填充。</p><Button tone="primary" onClick={() => void checkApiHealth()}><Wifi size={15} />重新连接</Button>{error && <ErrorBanner message={error} />}</div>;
  }

  return <div className="geo-shell">
    <aside className="geo-sidebar">
      <div className="geo-brand"><div className="geo-brand-mark">阿</div><div><strong>阿良OS-GEO</strong><span>LOCAL WORKBENCH</span></div></div>
      <div className="geo-sidebar-section">{navItems.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} className={({ isActive }) => `geo-nav-link ${isActive || (to === '/companies' && location.pathname.startsWith('/companies/')) ? 'active' : ''}`}><Icon size={17} />{label}</NavLink>)}</div>
      <div className="geo-sidebar-bottom">
        <div className="geo-sidebar-footer-tools">
          <span className="geo-health-indicator" title="本地 API 在线" aria-label="本地 API 在线"><span className="geo-health-dot" /></span>
          <span className="geo-sidebar-footer-spacer" />
          <IconButton label="打开命令面板" className="geo-sidebar-tool" onClick={() => setCommandOpen(true)}><CommandIcon size={16} /></IconButton>
          <IconButton label="恢复默认数据库" className="geo-sidebar-tool" onClick={() => { setDbPath(''); void loadOverview(); }}><RefreshCw size={16} /></IconButton>
        </div>
      </div>
    </aside>
    <main className="geo-main">
      <div className="geo-content"><ErrorBanner message={error} onRetry={() => void loadOverview()} /><Outlet /></div>
      {commandOpen && <div className="geo-modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setCommandOpen(false); }}><div className="geo-command-palette" role="dialog" aria-modal="true" aria-labelledby="geo-command-title"><div className="geo-command-head"><div><span className="geo-eyebrow">COMMAND</span><h2 id="geo-command-title">快速操作</h2></div><button className="geo-icon-button" onClick={() => setCommandOpen(false)} aria-label="关闭">×</button></div><div className="geo-command-list"><button onClick={() => { setCommandOpen(false); navigate('/overview'); }}><LayoutDashboard size={16} /><span><strong>回到运营总览</strong><small>查看公司状态、风险和系统门禁</small></span></button><button onClick={() => { setCommandOpen(false); navigate('/companies'); }}><Building2 size={16} /><span><strong>打开公司工作区</strong><small>搜索并进入客户公司</small></span></button><button onClick={() => { setCommandOpen(false); navigate('/companies?new=1'); }}><Plus size={16} /><span><strong>新增公司</strong><small>创建独立的策略、管线与检测项目</small></span><kbd>Ctrl N</kbd></button><button onClick={() => { setCommandOpen(false); navigate('/settings'); }}><Settings2 size={16} /><span><strong>打开系统设置</strong><small>配置模型、媒介、检测和数据库</small></span></button><button onClick={() => { setCommandOpen(false); void checkApiHealth().then((ok) => { if (ok) void loadOverview(); }); }}><RefreshCw size={16} /><span><strong>刷新工作区</strong><small>重新读取当前数据库和待处理错误</small></span></button></div></div></div>}
    </main>
  </div>;
};

export default MainLayout;
