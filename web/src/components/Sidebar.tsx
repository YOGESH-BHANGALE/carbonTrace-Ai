"use client";

import {
  Activity,
  AlertCircle,
  BarChart3,
  Clock,
  Cpu,
  Factory,
  LayoutDashboard,
  SlidersHorizontal,
  Sparkles,
  Upload,
  X,
  Zap,
  Leaf,
} from "lucide-react";

export type NavSection =
  | "overview"
  | "production_lines"
  | "energy"
  | "carbon"
  | "anomalies"
  | "simulations"
  | "batch_history";

interface SidebarProps {
  activeNav: NavSection;
  collapsed: boolean;
  mobileOpen: boolean;
  lineId: string;
  onSelectNav: (section: NavSection) => void;
  onOpenModal: (modal: "demo" | "metrics" | "import" | "factors") => void;
  onCloseMobile: () => void;
}

function BrandMark() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="2" y="2" width="20" height="20" rx="5" stroke="#1A1F36" strokeWidth="1.75" />
      <path d="M6.5 14.5L10 11L13 13.5L17.5 8.5" stroke="#1A1F36" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="17.5" cy="8.5" r="1.5" fill="#635BFF" />
    </svg>
  );
}

const WORKSPACE_ITEMS: Array<{ id: NavSection; label: string; icon: typeof LayoutDashboard }> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "production_lines", label: "Production lines", icon: Factory },
  { id: "energy", label: "Energy analytics", icon: Zap },
  { id: "carbon", label: "Carbon emissions", icon: Leaf },
  { id: "anomalies", label: "Anomalies", icon: AlertCircle },
  { id: "simulations", label: "Simulations", icon: Sparkles },
];

const DATA_ITEMS: Array<{
  id: "batch_history" | "import" | "factors" | "metrics";
  label: string;
  icon: typeof Clock;
}> = [
  { id: "batch_history", label: "Batch history", icon: Clock },
  { id: "import", label: "Import data", icon: Upload },
  { id: "factors", label: "Emission factors", icon: SlidersHorizontal },
  { id: "metrics", label: "Model performance", icon: Cpu },
];

export function Sidebar({
  activeNav,
  collapsed,
  mobileOpen,
  lineId,
  onSelectNav,
  onOpenModal,
  onCloseMobile,
}: SidebarProps) {
  const widthClass = collapsed ? "w-[64px]" : "w-[224px]";

  const content = (isMobileDrawer: boolean) => {
    const showText = isMobileDrawer || !collapsed;
    return (
      <div className="flex h-full flex-col bg-sidebar border-r border-hairline">
        {/* Wordmark */}
        <div className="flex h-[60px] shrink-0 items-center justify-between px-4">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <BrandMark />
            {showText && (
              <span className="text-[15px] font-semibold tracking-tight text-ink whitespace-nowrap">
                CarbonTrace
              </span>
            )}
          </div>
          {isMobileDrawer && (
            <button
              onClick={onCloseMobile}
              aria-label="Close navigation"
              className="rounded-md p-1 text-inkSecondary hover:bg-hairline/60 hover:text-ink"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Plant / Line selector */}
        {showText && (
          <div className="px-3 pb-4">
            <div className="flex items-center justify-between rounded-md border border-hairline bg-canvas px-2.5 py-1.5">
              <div className="flex items-center gap-2 min-w-0">
                <Activity className="h-3.5 w-3.5 shrink-0 text-inkSecondary" />
                <div className="min-w-0">
                  <div className="truncate text-[13px] font-medium text-ink leading-tight">
                    Dairy Line {lineId}
                  </div>
                  <div className="text-[11px] text-inkSecondary leading-tight">
                    Single-line demo
                  </div>
                </div>
              </div>
              <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-statusSuccess" title="Active" />
            </div>
          </div>
        )}

        {/* Navigation groups */}
        <nav className="flex-1 overflow-y-auto px-2.5 pb-4 space-y-6">
          <div>
            {showText && (
              <div className="mb-1.5 px-2 text-[12px] font-medium text-inkSecondary">
                Workspace
              </div>
            )}
            <ul className="space-y-0.5">
              {WORKSPACE_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = activeNav === item.id;
                return (
                  <li key={item.id}>
                    <button
                      onClick={() => {
                        onSelectNav(item.id);
                        if (isMobileDrawer) onCloseMobile();
                      }}
                      title={showText ? undefined : item.label}
                      className={`flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[14px] font-medium transition-colors duration-150 ${
                        active
                          ? "bg-accentSoft text-accent"
                          : "text-inkSecondary hover:bg-hairline/50 hover:text-ink"
                      } ${showText ? "justify-start" : "justify-center"}`}
                    >
                      <Icon className="h-[17px] w-[17px] shrink-0" strokeWidth={1.75} />
                      {showText && <span className="truncate">{item.label}</span>}
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>

          <div>
            {showText && (
              <div className="mb-1.5 px-2 text-[12px] font-medium text-inkSecondary">
                Data management
              </div>
            )}
            <ul className="space-y-0.5">
              {DATA_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = item.id === "batch_history" && activeNav === "batch_history";
                return (
                  <li key={item.id}>
                    <button
                      onClick={() => {
                        if (item.id === "batch_history") {
                          onSelectNav("batch_history");
                        } else {
                          onOpenModal(item.id);
                        }
                        if (isMobileDrawer) onCloseMobile();
                      }}
                      title={showText ? undefined : item.label}
                      className={`flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[14px] font-medium transition-colors duration-150 ${
                        active
                          ? "bg-accentSoft text-accent"
                          : "text-inkSecondary hover:bg-hairline/50 hover:text-ink"
                      } ${showText ? "justify-start" : "justify-center"}`}
                    >
                      <Icon className="h-[17px] w-[17px] shrink-0" strokeWidth={1.75} />
                      {showText && <span className="truncate">{item.label}</span>}
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        </nav>

        {/* Footer subtle reference action */}
        {showText && (
          <div className="border-t border-hairline p-3">
            <button
              onClick={() => {
                onOpenModal("demo");
                if (isMobileDrawer) onCloseMobile();
              }}
              className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-[13px] font-medium text-inkSecondary transition-colors hover:bg-hairline/50 hover:text-ink"
            >
              <BarChart3 className="h-4 w-4 shrink-0" strokeWidth={1.75} />
              <span className="truncate">Steam Reveal Fixture</span>
            </button>
            <p className="mt-2 px-2 text-[11px] leading-relaxed text-inkMuted">
              Thermax InnoMax 2.0
              <br />
              Simulated · Advisory only
            </p>
          </div>
        )}
      </div>
    );
  };

  return (
    <>
      {/* Desktop fixed sidebar */}
      <aside
        className={`hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:block transition-all duration-180 ${widthClass}`}
      >
        {content(false)}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div
            className="absolute inset-0 bg-ink/25 transition-opacity"
            onClick={onCloseMobile}
          />
          <aside className="relative z-10 h-full w-[240px] shadow-lg">
            {content(true)}
          </aside>
        </div>
      )}
    </>
  );
}
