import { useEffect, useState } from "react";
import { ArrowLeft, Download, FolderOpen, History, Minus, Settings, X } from "lucide-react";
import { DownloadsPopover } from "./components/DownloadsPopover";
import { LibraryWorkspace } from "./components/LibraryWorkspace";
import { SeasonalOverlay } from "./components/SeasonalOverlay";
import { SettingsPanel } from "./components/SettingsPanel";
import { WorkbenchWorkspace } from "./components/WorkbenchWorkspace";
import { cn } from "./lib/utils";
import type { AppStateSnapshot, QtBridge } from "./types";

type NavId = "bench" | "library" | "settings";

function MutaMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} fill="none" aria-hidden="true">
      <path d="M15.5 24.5C19.2 14.8 29.5 9.8 39.8 12.6C47.2 14.6 52.6 20.6 54.2 28.2" stroke="var(--accent-hover)" strokeWidth="6.8" strokeLinecap="round" />
      <path d="M46.5 20.2L58.5 29L47.8 32L51.6 24.6L46.5 20.2Z" fill="var(--accent-hover)" />
      <path d="M45.5 13L53.8 11L48.8 18.4Z" fill="var(--accent)" />
      <circle cx="51" cy="26.5" r="1.7" fill="var(--bg)" />
      <path d="M48.5 39.5C44.8 49.2 34.5 54.2 24.2 51.4C16.8 49.4 11.4 43.4 9.8 35.8" stroke="#2563EB" strokeWidth="6.8" strokeLinecap="round" />
      <path d="M17.5 43.8L5.5 35L16.2 32L12.4 39.4L17.5 43.8Z" fill="var(--accent)" />
      <path d="M18.5 51L10.2 53L15.2 45.6Z" fill="#2563EB" />
    </svg>
  );
}

const FALLBACK_STATE: AppStateSnapshot = {
  version: "2.2.0",
  files: [],
  convertTargets: [],
  availableTools: [],
  fileActions: [],
  conversionMatrix: {},
  library: [],
  toolchain: [],
  settings: {
    language: "tr",
    theme: "muta-blue",
    resolved_theme: "muta-blue",
    seasonal_effects: true,
    global_wheel_enabled: true,
    wheel_toggle_hotkey: "F6",
    trim_in_hotkey: "I",
    trim_out_hotkey: "O",
    batch_download_subfolder: true,
    context_menu_enabled: false,
    chord_tools: "Ctrl",
    chord_convert: "Shift",
    chord_actions: "Alt",
    wheel_style: "glass",
    wheel_scale: 1,
    sound_feedback: true,
    sound_volume: 70,
    photo_studio_window_size: "fullscreen",
    video_studio_window_size: "compact",
    show_live_preview: true,
    show_result_toast: true,
    keep_in_tray: true,
    launch_at_login: false,
    auto_check_updates: true,
    pause_on_fullscreen: true,
    excluded_apps: ["Valorant", "League of Legends"],
    output_mode: "alongside",
    custom_output_dir: "",
    web_download_dir: "",
    web_cookies_browser: "none",
    image_quality: 88,
    webp_quality: 85,
    video_crf: 24,
    audio_bitrate: "192k",
    keep_metadata: true,
    download_connections: 32,
    speed_limit_mbps: 0,
    game_mode_enabled: true,
    game_mode_limit_mbps: 2,
    auto_categorize_downloads: true,
    auto_extract_zip: false,
    post_download_action: "none",
    hf_token: "",
  },
  busy: false,
  statusText: "Hazır",
  activeTab: "bench",
  webProbe: { loading: false, text: "", url: "" },
  webDownload: { active: false, label: "" },
  engine: {
    available: false,
    starting: true,
    ready: false,
    error: "",
    downloads: [],
    totalSpeedBps: 0,
    activeCount: 0,
    activeGame: null,
    effectiveLimitBps: 0,
  },
  hf: { loading: false, error: "", repo: null },
  browserBridge: {
    available: false,
    chromiumExtDir: "",
    firefoxExtDir: "",
    browsers: {},
  },
  shaResult: null,
};

function normalizeTab(raw?: string): NavId {
  if (raw === "library" || raw === "settings") return raw;
  return "bench";
}

export default function App() {
  const [bridge, setBridge] = useState<QtBridge | null>(null);
  const [state, setState] = useState<AppStateSnapshot>(FALLBACK_STATE);
  const [tab, setTab] = useState<NavId>("bench");
  const [dlOpen, setDlOpen] = useState(false);
  const [toastId, setToastId] = useState<string | null>(null);

  useEffect(() => {
    const res = state.lastResult;
    if (!res || state.settings.show_result_toast === false) return;
    setToastId(res.id);
    const t = window.setTimeout(() => {
      setToastId((cur) => (cur === res.id ? null : cur));
    }, 6500);
    return () => window.clearTimeout(t);
  }, [state.lastResult?.id, state.settings.show_result_toast]);

  useEffect(() => {
    if (window.qt && window.QWebChannel) {
      new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
        const b = channel.objects.bridge;
        setBridge(b);
        const applyRaw = (raw: string) => {
          try {
            const parsed = JSON.parse(raw) as AppStateSnapshot;
            setState(parsed);
            setTab(normalizeTab(parsed.activeTab));
          } catch {}
        };
        b.getState(applyRaw);
        b.stateChanged.connect(applyRaw);
      });
    }
  }, []);

  useEffect(() => {
    const html = document.documentElement;
    const t = state.settings.resolved_theme || "dark";
    const fx = state.settings.seasonal_effects !== false;
    html.setAttribute("data-theme", t);
    html.setAttribute("data-seasonal-fx", fx ? "on" : "off");
    html.classList.toggle("light", t === "light");
    html.classList.toggle("dark", t !== "light");
  }, [state.settings.resolved_theme, state.settings.seasonal_effects]);

  const selectTab = (next: NavId) => {
    setTab(next);
    bridge?.setTab(next);
  };

  const activeDownloads = state.engine.downloads.filter(
    (d) =>
      !d.inTrash &&
      (d.status === "downloading" ||
        d.status === "connecting" ||
        d.status === "retrying" ||
        d.status === "processing" ||
        d.status === "queued")
  );
  const isDownloading = activeDownloads.length > 0 || Boolean(state.webDownload?.active);
  const avgPct =
    activeDownloads.length > 0
      ? Math.min(
          100,
          Math.max(
            0,
            Math.round(
              activeDownloads.reduce(
                (acc, d) => acc + (typeof d.percent === "number" ? d.percent : 0),
                0
              ) / activeDownloads.length
            )
          )
        )
      : 0;

  const runningJobs = (state.activeJobs || []).filter((j) => j.status === "running");
  const topJobPct = runningJobs.length > 0 ? runningJobs[0].percent : 0;
  const resolvedTheme = state.settings.resolved_theme || "muta-blue";
  const seasonalFxOn = state.settings.seasonal_effects !== false;
  const seasonalBadge =
    resolvedTheme === "winter"
      ? "❄ Ayaz"
      : resolvedTheme === "christmas"
      ? "🎄 Yılbaşı"
      : resolvedTheme === "newyear"
      ? "✦ 2027"
      : null;

  return (
    <div className="app-shell-border relative flex h-screen w-screen flex-col overflow-hidden bg-[var(--bg)] text-[var(--text)]">
      <SeasonalOverlay theme={resolvedTheme} enabled={seasonalFxOn} />
      {/* Single-Piece Unified Title Bar */}
      <header
        onMouseDown={(e) => {
          if (e.button === 0) bridge?.startWindowDrag();
        }}
        className="drag-region flex h-12 shrink-0 items-center justify-between gap-2 border-b border-[var(--border)] bg-[var(--bar)] pl-4 pr-2.5"
      >
        <button
          onMouseDown={(e) => e.stopPropagation()}
          onClick={() => selectTab("bench")}
          className="flex items-center gap-2.5 cursor-pointer group"
          title="Ana Ekrana Dön"
        >
          {tab !== "bench" ? (
            <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg border border-[var(--border-strong)] bg-[var(--surface-2)] text-[var(--text-soft)] group-hover:text-[var(--accent)] group-hover:border-[var(--accent-border)] transition-colors">
              <ArrowLeft className="h-3.5 w-3.5" strokeWidth={2} />
            </span>
          ) : (
            <MutaMark className="h-7 w-7 shrink-0" />
          )}
          <span className="text-[14.5px] font-semibold tracking-tight text-[var(--text)]">
            {tab === "bench" ? "Muta" : "Ana Ekran"}
          </span>
          {tab === "bench" && seasonalBadge && seasonalFxOn && (
            <span className="rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2 py-0.5 text-[10.5px] font-semibold text-[var(--accent)]">
              {seasonalBadge}
            </span>
          )}
        </button>

        {/* Right Actions + Native Window Controls */}
        <div
          onMouseDown={(e) => e.stopPropagation()}
          className="flex items-center gap-1"
        >
          <button
            onClick={() => setDlOpen((prev) => !prev)}
            className={cn(
              "inline-flex h-8 items-center justify-center gap-1.5 rounded-full border transition-colors cursor-pointer",
              isDownloading || state.busy ? "px-2.5" : "w-8",
              dlOpen || isDownloading || state.busy
                ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--muted)] hover:text-[var(--text)]"
            )}
            title="İndirmeler ve İşlemler"
          >
            {isDownloading || state.busy || runningJobs.length > 0 ? (
              <>
                <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)] animate-pulse" />
                <span className="text-[11px] font-semibold tabular">
                  {activeDownloads.length > 0
                    ? `%${avgPct}`
                    : runningJobs.length > 0
                    ? `İşleniyor %${topJobPct}`
                    : "İşleniyor"}
                </span>
              </>
            ) : (
              <Download className="h-3.5 w-3.5" strokeWidth={1.9} />
            )}
          </button>

          <button
            onClick={() => selectTab(tab === "library" ? "bench" : "library")}
            className={cn(
              "grid h-8 w-8 place-items-center rounded-full border transition-colors cursor-pointer",
              tab === "library"
                ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--muted)] hover:text-[var(--text)]"
            )}
            title="Geçmiş"
          >
            <History className="h-3.5 w-3.5" strokeWidth={1.9} />
          </button>

          <button
            onClick={() => selectTab(tab === "settings" ? "bench" : "settings")}
            className={cn(
              "grid h-8 w-8 place-items-center rounded-full border transition-colors cursor-pointer",
              tab === "settings"
                ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--muted)] hover:text-[var(--text)]"
            )}
            title="Ayarlar"
          >
            <Settings className="h-3.5 w-3.5" strokeWidth={1.9} />
          </button>

          <span className="mx-1 h-4 w-px bg-[var(--border)]" />

          <button
            onClick={() => bridge?.minimizeWindow()}
            className="grid h-8 w-8 place-items-center rounded-lg text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] transition-colors cursor-pointer"
            title="Küçült"
          >
            <Minus className="h-3.5 w-3.5" strokeWidth={2} />
          </button>

          <button
            onClick={() => bridge?.closeWindow()}
            className="grid h-8 w-8 place-items-center rounded-lg text-[var(--muted)] hover:bg-[var(--danger)] hover:text-white transition-colors cursor-pointer"
            title="Kapat"
          >
            <X className="h-3.5 w-3.5" strokeWidth={2} />
          </button>
        </div>
      </header>

      {/* Top-Right Edge-Style Downloads & Jobs Popover */}
      {dlOpen && (
        <>
          <div
            className="fixed inset-0 z-30"
            onClick={() => setDlOpen(false)}
          />
          <DownloadsPopover
            bridge={bridge}
            engine={state.engine}
            settings={state.settings}
            webProbe={state.webProbe}
            webDownload={state.webDownload}
            hf={state.hf}
            shaResult={state.shaResult}
            busy={state.busy}
            activeJobs={state.activeJobs}
            statusText={state.statusText}
            onClose={() => setDlOpen(false)}
            onSentToBench={() => {
              setDlOpen(false);
              selectTab("bench");
            }}
          />
        </>
      )}

      {/* Slim Auto-Update Notification Bar */}
      {state.update &&
        !state.update.dismissed &&
        (state.update.status === "available" ||
          state.update.status === "downloading" ||
          state.update.status === "installing") && (
          <div className="flex shrink-0 items-center gap-3 border-b border-[var(--accent-border)] bg-[var(--accent-soft)] px-4 py-2 text-[12px]">
            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <span className="truncate font-semibold text-[var(--accent)]">
                {state.update.status === "available" &&
                  `Yeni sürüm hazır: ${state.update.latestVersion}`}
                {state.update.status === "downloading" &&
                  `Güncelleme indiriliyor... %${state.update.progress}`}
                {state.update.status === "installing" &&
                  "Kurulum başlatılıyor, Muta kapanacak..."}
              </span>
              {state.update.status === "downloading" && (
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg)]/60">
                  <div
                    className="h-full rounded-full bg-[var(--accent)] transition-all duration-200"
                    style={{ width: `${Math.min(100, Math.max(0, state.update.progress))}%` }}
                  />
                </div>
              )}
            </div>
            {state.update.status === "available" && (
              <>
                <button
                  onClick={() => bridge?.installUpdate?.()}
                  className="shrink-0 rounded-lg bg-[var(--accent)] px-3 py-1 text-[11.5px] font-semibold text-[var(--accent-fg)] hover:opacity-90 cursor-pointer"
                >
                  Güncelle
                </button>
                <button
                  onClick={() => bridge?.dismissUpdate?.()}
                  className="shrink-0 text-[var(--muted)] hover:text-[var(--text)] cursor-pointer"
                  aria-label="Kapat"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </>
            )}
          </div>
        )}

      {/* Main Single-Column Workspace */}
      <main className="flex-1 min-h-0 overflow-hidden p-5">
        {tab === "bench" && (
          <WorkbenchWorkspace
            bridge={bridge}
            files={state.files}
            convertTargets={state.convertTargets}
            availableTools={state.availableTools}
            fileActions={state.fileActions}
            conversionMatrix={state.conversionMatrix}
            library={state.library}
            engine={state.engine}
            settings={state.settings}
            webProbe={state.webProbe}
            webDownload={state.webDownload}
            hf={state.hf}
            busy={false}
          />
        )}
        {tab === "library" && (
          <LibraryWorkspace bridge={bridge} entries={state.library} />
        )}
        {tab === "settings" && (
          <SettingsPanel
            bridge={bridge}
            settings={state.settings}
            toolchain={state.toolchain}
            browserBridge={state.browserBridge}
            version={state.version}
            updateState={state.update}
          />
        )}
      </main>

      {/* Mini Sonuç Kapsülü (Floating Toast) */}
      {toastId && state.lastResult && state.lastResult.id === toastId && state.settings.show_result_toast !== false && (
        <div className="fixed bottom-10 right-4 z-50 flex items-center gap-2.5 rounded-2xl border border-[var(--accent-border)] bg-[var(--surface)] px-3.5 py-2.5 shadow-2xl">
          <div className="min-w-0">
            <div className="truncate max-w-[220px] text-[12px] font-semibold text-[var(--text)]">
              {state.lastResult.fileName}
            </div>
            <div className="font-mono text-[11px] text-[var(--accent)]">
              {state.lastResult.beforeBytes > 0
                ? `${(state.lastResult.beforeBytes / 1048576).toFixed(1)} MB → ${(state.lastResult.afterBytes / 1048576).toFixed(1)} MB`
                : state.lastResult.operation}
            </div>
          </div>
          <button
            onClick={() => bridge?.revealPath(state.lastResult!.outputPath)}
            className="inline-flex h-7 items-center gap-1 rounded-lg bg-[var(--accent-soft)] px-2.5 text-[11px] font-semibold text-[var(--accent)] hover:bg-[var(--accent)] hover:text-[var(--accent-fg)] cursor-pointer"
          >
            <FolderOpen className="h-3 w-3" />
            Aç
          </button>
          <button
            onClick={() => setToastId(null)}
            className="text-[var(--muted)] hover:text-[var(--text)] cursor-pointer"
            aria-label="Kapat"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Slim Bottom Status Bar */}
      <footer className="flex h-7 shrink-0 items-center justify-between gap-2 border-t border-[var(--border)] bg-[var(--bar)] px-4 text-[11.5px] text-[var(--muted)]">
        <span className="truncate">{state.statusText}</span>
        <span className="shrink-0 font-mono text-[10.5px] opacity-70">v{state.version}</span>
      </footer>
    </div>
  );
}
