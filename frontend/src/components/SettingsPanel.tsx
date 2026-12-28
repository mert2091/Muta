import { useEffect, useState } from "react";
import { FolderOpen, RefreshCw, ShieldCheck } from "lucide-react";
import { cn } from "../lib/utils";
import type { AppSettingsDTO, BrowserBridgeDTO, QtBridge, ToolchainDTO, UpdateStateDTO } from "../types";

type SettingsTabId = "genel" | "gorunum" | "kisayollar" | "indirmeler";

const THEME_OPTIONS = [
  { id: "muta-blue", label: "Muta · Mavi", swatch: "linear-gradient(135deg,#090e18 50%,#60a5e8 50%)" },
  { id: "dark", label: "Koyu · Zümrüt", swatch: "linear-gradient(135deg,#0b0f17 50%,#34eca0 50%)" },
  { id: "neon", label: "Gece Neon", swatch: "linear-gradient(135deg,#06080f 50%,#d3f51d 50%)" },
  { id: "summit", label: "Buzul Lacivert", swatch: "linear-gradient(135deg,#081229 50%,#60a5e8 50%)" },
  { id: "light", label: "Açık", swatch: "linear-gradient(135deg,#f3f6fa 50%,#047857 50%)" },
  { id: "system", label: "Sistem", swatch: "linear-gradient(135deg,#0b0f17 50%,#e2e8f0 50%)" },
];

const SEASONAL_THEME_OPTIONS = [
  { id: "winter", label: "Kış · Ayaz", swatch: "linear-gradient(135deg,#071016 50%,#5ce1f2 50%)" },
  { id: "christmas", label: "Yılbaşı · Çam & Kızılcık", swatch: "linear-gradient(135deg,#08110d 50%,#f45b69 50%)" },
  { id: "newyear", label: "Yeni Yıl · Şampanya 2027", swatch: "linear-gradient(135deg,#0a0913 50%,#f2c96b 50%)" },
];

const CHORD_OPTIONS = ["Ctrl", "Shift", "Alt", "Ctrl+Shift", "Ctrl+Alt", "Shift+Alt"];

type QualityPresetId = "small" | "balanced" | "high";

const QUALITY_PRESETS: Record<
  QualityPresetId,
  { label: string; desc: string; image_quality: number; webp_quality: number; video_crf: number }
> = {
  small: {
    label: "Küçük Boyut",
    desc: "Dosya boyutunu olabildiğince küçültür; paylaşım ve hızlı gönderim için idealdir.",
    image_quality: 72,
    webp_quality: 68,
    video_crf: 30,
  },
  balanced: {
    label: "Dengeli",
    desc: "Görsel ve video işlemlerinde kalite ile dosya boyutunu dengeler.",
    image_quality: 88,
    webp_quality: 85,
    video_crf: 24,
  },
  high: {
    label: "Yüksek Kalite",
    desc: "En yüksek netliği korur; arşivleme ve baskı için daha büyük dosya üretir.",
    image_quality: 95,
    webp_quality: 94,
    video_crf: 18,
  },
};

function detectPreset(s: AppSettingsDTO): QualityPresetId {
  if (s.image_quality <= 78 && s.video_crf >= 28) return "small";
  if (s.image_quality >= 93 && s.video_crf <= 20) return "high";
  return "balanced";
}

function formatKeyEvent(e: KeyboardEvent): string | null {
  const k = e.key;
  if (k === "Control" || k === "Shift" || k === "Alt" || k === "Meta") return null;
  const parts: string[] = [];
  if (e.ctrlKey) parts.push("Ctrl");
  if (e.altKey) parts.push("Alt");
  if (e.shiftKey) parts.push("Shift");
  if (/^F([1-9]|1[0-2])$/i.test(k)) {
    parts.push(k.toUpperCase());
  } else if (/^[a-z0-9]$/i.test(k)) {
    parts.push(k.toUpperCase());
  } else {
    return null;
  }
  return parts.join("+");
}

function ToggleRow({
  title,
  subtitle,
  checked,
  onChange,
}: {
  title: string;
  subtitle?: string;
  checked: boolean;
  onChange: (next: boolean) => void;
}) {
  return (
    <label className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5 cursor-pointer">
      <div className="flex flex-col min-w-0">
        <span className="text-[12.5px] font-medium text-[var(--text)]">{title}</span>
        {subtitle && <span className="text-[11px] text-[var(--muted)]">{subtitle}</span>}
      </div>
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="h-4 w-4 shrink-0 accent-[var(--accent)]"
      />
    </label>
  );
}

export function SettingsPanel({
  bridge,
  settings,
  toolchain,
  browserBridge,
  version,
  updateState,
}: {
  bridge: QtBridge | null;
  settings: AppSettingsDTO;
  toolchain: ToolchainDTO[];
  browserBridge: BrowserBridgeDTO;
  version: string;
  updateState?: UpdateStateDTO;
}) {
  const [subTab, setSubTab] = useState<SettingsTabId>("genel");
  const [recordingKey, setRecordingKey] = useState<null | "wheel" | "trimIn" | "trimOut">(null);

  const update = (patch: Partial<AppSettingsDTO>) => {
    bridge?.saveSettings(JSON.stringify({ ...settings, ...patch }));
  };

  useEffect(() => {
    if (!recordingKey) return;
    const onKeyDown = (e: KeyboardEvent) => {
      e.preventDefault();
      e.stopPropagation();
      if (e.key === "Escape") {
        setRecordingKey(null);
        return;
      }
      const spec = formatKeyEvent(e);
      if (spec) {
        if (recordingKey === "wheel") update({ wheel_toggle_hotkey: spec });
        else if (recordingKey === "trimIn") update({ trim_in_hotkey: spec });
        else if (recordingKey === "trimOut") update({ trim_out_hotkey: spec });
        setRecordingKey(null);
      }
    };
    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [recordingKey, settings]);

  const activePreset = detectPreset(settings);
  const visibleTools = toolchain.filter((t) => t.name.toLowerCase() !== "muta-engine");
  const hotkeyLabel = settings.wheel_toggle_hotkey || "F6";
  const trimInLabel = settings.trim_in_hotkey || "I";
  const trimOutLabel = settings.trim_out_hotkey || "O";
  const batchFolder = settings.batch_download_subfolder ?? true;

  return (
    <div className="flex h-full flex-col gap-3.5 overflow-y-auto pr-0.5 pb-2">
      <div className="flex items-center justify-between shrink-0">
        <div>
          <h1 className="text-[17px] font-semibold tracking-tight text-[var(--text)]">Ayarlar</h1>
          <p className="text-[12.5px] text-[var(--muted)]">
            Genel, görünüm, kısayollar ve indirme tercihleri
          </p>
        </div>
        <span className="font-mono text-[11.5px] text-[var(--muted)]">v{version}</span>
      </div>

      {/* 4-Tab Segmented Bar */}
      <div className="grid shrink-0 grid-cols-4 gap-1 rounded-xl border border-[var(--border)] bg-[var(--input)] p-1">
        {(
          [
            ["genel", "Genel"],
            ["gorunum", "Görünüm"],
            ["kisayollar", "Kısayollar"],
            ["indirmeler", "İndirmeler"],
          ] as [SettingsTabId, string][]
        ).map(([id, label]) => (
          <button
            key={id}
            onClick={() => {
              setRecordingKey(null);
              setSubTab(id);
            }}
            className={cn(
              "h-9 rounded-lg text-[12.5px] font-semibold transition-colors cursor-pointer",
              subTab === id
                ? "bg-[var(--accent-soft)] text-[var(--accent)] ring-1 ring-[var(--accent-border)]"
                : "text-[var(--text-soft)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {/* TAB 1: GENEL */}
      {subTab === "genel" && (
        <>
          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <div>
              <h2 className="text-[14px] font-semibold text-[var(--text)]">Kalite Tercihi</h2>
              <p className="mt-0.5 text-[12px] text-[var(--muted)]">
                {QUALITY_PRESETS[activePreset].desc}
              </p>
            </div>

            <div className="grid grid-cols-3 gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--input)] p-1">
              {(["small", "balanced", "high"] as QualityPresetId[]).map((id) => {
                const preset = QUALITY_PRESETS[id];
                const selected = activePreset === id;
                return (
                  <button
                    key={id}
                    onClick={() =>
                      update({
                        image_quality: preset.image_quality,
                        webp_quality: preset.webp_quality,
                        video_crf: preset.video_crf,
                      })
                    }
                    className={cn(
                      "h-9 rounded-lg text-[12.5px] font-semibold transition-colors cursor-pointer",
                      selected
                        ? "bg-[var(--accent-soft)] text-[var(--accent)] ring-1 ring-[var(--accent-border)]"
                        : "text-[var(--text-soft)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
                    )}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>

            <details className="border-t border-[var(--border)] pt-2.5">
              <summary className="cursor-pointer select-none text-[12px] text-[var(--muted)] hover:text-[var(--text-soft)]">
                Gelişmiş teknik değerler
              </summary>
              <div className="mt-2.5 grid grid-cols-3 gap-2">
                <label className="flex flex-col gap-1">
                  <span className="text-[11px] text-[var(--muted)]">JPG (%)</span>
                  <input
                    type="number"
                    min={10}
                    max={100}
                    value={settings.image_quality}
                    onChange={(e) =>
                      update({ image_quality: Math.max(10, Math.min(100, Number(e.target.value) || 88)) })
                    }
                    className="h-8 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 font-mono text-[12px] text-[var(--text)]"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-[11px] text-[var(--muted)]">WEBP (%)</span>
                  <input
                    type="number"
                    min={10}
                    max={100}
                    value={settings.webp_quality}
                    onChange={(e) =>
                      update({ webp_quality: Math.max(10, Math.min(100, Number(e.target.value) || 85)) })
                    }
                    className="h-8 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 font-mono text-[12px] text-[var(--text)]"
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-[11px] text-[var(--muted)]">Video CRF</span>
                  <input
                    type="number"
                    min={16}
                    max={36}
                    value={settings.video_crf}
                    onChange={(e) =>
                      update({ video_crf: Math.max(16, Math.min(36, Number(e.target.value) || 24)) })
                    }
                    className="h-8 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 font-mono text-[12px] text-[var(--text)]"
                  />
                </label>
              </div>
            </details>
          </section>

          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="text-[14px] font-semibold text-[var(--text)]">Çıktı Konumu</h2>

            <select
              value={settings.output_mode}
              onChange={(e) =>
                update({ output_mode: e.target.value as "alongside" | "custom" | "ask" })
              }
              className="h-9 rounded-xl border border-[var(--border-strong)] bg-[var(--input)] px-3 text-[12.5px] text-[var(--text)] cursor-pointer"
            >
              <option value="alongside">Orijinal dosyanın yanına</option>
              <option value="custom">Özel klasöre</option>
              <option value="ask">Her seferinde sor</option>
            </select>

            <div className="rounded-lg border border-[var(--border)] border-l-[3px] border-l-[var(--accent)] bg-[var(--surface-2)] px-3 py-2 text-[12px] text-[var(--text-soft)]">
              Panodan yapıştırılan görseller ve indirmeler doğrudan <strong>İndirilenler</strong> klasörüne kaydedilir.
            </div>

            {settings.output_mode === "custom" && (
              <div className="flex items-center justify-between gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2">
                <span className="truncate font-mono text-[11px] text-[var(--muted)]">
                  {settings.custom_output_dir || "Seçilmedi"}
                </span>
                <button
                  onClick={() => bridge?.chooseCustomOutDir()}
                  className="shrink-0 rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 py-1 text-[11.5px] text-[var(--text-soft)] cursor-pointer"
                >
                  Seç
                </button>
              </div>
            )}

            <ToggleRow
              title="Çıktıda EXIF / konum verisini koru"
              checked={settings.keep_metadata}
              onChange={(v) => update({ keep_metadata: v })}
            />
            <ToggleRow
              title="Windows ile başlat"
              subtitle="Bilgisayar açıldığında arka planda hazır başlar"
              checked={settings.launch_at_login}
              onChange={(v) => update({ launch_at_login: v })}
            />
            <ToggleRow
              title="Kapatınca sistem tepsisine küçült"
              subtitle="Pencere kapansa da masaüstü çarkı çalışmaya devam eder"
              checked={settings.keep_in_tray}
              onChange={(v) => update({ keep_in_tray: v })}
            />
          </section>

          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-[var(--text)]">Güncellemeler</h2>
              <span className="rounded-md bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[11px] text-[var(--muted)]">
                Muta v{version}
              </span>
            </div>

            {updateState && updateState.status !== "idle" && (
              <div
                className={cn(
                  "rounded-xl border px-3 py-2 text-[12px]",
                  updateState.status === "available"
                    ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                    : updateState.status === "error"
                    ? "border-[var(--danger)]/40 bg-[var(--danger-soft)] text-[var(--danger)]"
                    : updateState.status === "upToDate"
                    ? "border-[var(--ok)]/30 bg-[var(--ok-soft)] text-[var(--ok)]"
                    : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-soft)]"
                )}
              >
                {updateState.status === "checking" && "GitHub üzerinden güncellemeler denetleniyor..."}
                {updateState.status === "upToDate" && `Güncel sürümü kullanıyorsunuz (v${version}).`}
                {updateState.status === "available" && `Yeni sürüm mevcut: ${updateState.latestVersion}`}
                {updateState.status === "downloading" && `İndiriliyor... %${updateState.progress}`}
                {updateState.status === "installing" && "Kurulum başlatılıyor, Muta yeniden açılacak..."}
                {updateState.status === "error" && (updateState.error || "Güncelleme denetlenemedi.")}
              </div>
            )}

            <ToggleRow
              title="Açılışta güncellemeleri otomatik denetle"
              subtitle="Yeni sürüm yayınlandığında üstte sade bir bildirim gösterir"
              checked={settings.auto_check_updates !== false}
              onChange={(v) => update({ auto_check_updates: v })}
            />

            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => bridge?.checkForUpdates?.()}
                disabled={
                  updateState?.status === "checking" ||
                  updateState?.status === "downloading" ||
                  updateState?.status === "installing"
                }
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--surface-2)] px-3 text-[12px] font-medium text-[var(--text)] hover:bg-[var(--surface-3)] disabled:opacity-50 cursor-pointer"
              >
                <RefreshCw
                  className={cn("h-3.5 w-3.5", updateState?.status === "checking" && "animate-spin")}
                />
                Güncellemeleri Denetle
              </button>

              {updateState?.status === "available" && (
                <>
                  <button
                    onClick={() => bridge?.installUpdate?.()}
                    className="inline-flex h-8 items-center rounded-lg bg-[var(--accent)] px-3 text-[12px] font-semibold text-[var(--accent-fg)] hover:opacity-90 cursor-pointer"
                  >
                    Kur ({updateState.latestVersion})
                  </button>
                  <button
                    onClick={() => bridge?.openReleasePage?.()}
                    className="inline-flex h-8 items-center rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 text-[12px] text-[var(--text-soft)] hover:bg-[var(--surface-3)] cursor-pointer"
                  >
                    Sürüm Notları
                  </button>
                </>
              )}
            </div>
          </section>

          <section className="card-hi flex flex-wrap items-center gap-1.5 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-3 text-[11.5px]">
            {visibleTools.map((tool) => (
              <span
                key={tool.name}
                className={cn(
                  "rounded-md px-2 py-0.5 font-mono text-[11px]",
                  tool.available
                    ? "bg-[var(--ok-soft)] text-[var(--ok)]"
                    : "bg-[var(--danger-soft)] text-[var(--danger)]"
                )}
              >
                {tool.name}
              </span>
            ))}
            <button
              onClick={() => bridge?.rescanTools()}
              className="ml-auto inline-flex h-7 items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 text-[11px] text-[var(--text-soft)] cursor-pointer"
            >
              <RefreshCw className="h-3 w-3" />
              Araçları Tara
            </button>
          </section>
        </>
      )}

      {/* TAB 2: GÖRÜNÜM */}
      {subTab === "gorunum" && (
        <>
          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="text-[14px] font-semibold text-[var(--text)]">Tema</h2>
            <div className="grid grid-cols-2 gap-2">
              {THEME_OPTIONS.map((t) => (
                <button
                  key={t.id}
                  onClick={() => update({ theme: t.id })}
                  className={cn(
                    "flex items-center gap-2.5 rounded-xl border px-3 py-2.5 text-left text-[13px] font-semibold transition-colors cursor-pointer",
                    settings.theme === t.id
                      ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                      : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text)] hover:bg-[var(--surface-3)]"
                  )}
                >
                  <span
                    className="h-6 w-6 shrink-0 rounded-md border border-white/20"
                    style={{ background: t.swatch }}
                  />
                  <span>{t.label}</span>
                </button>
              ))}
            </div>
          </section>

          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="text-[14px] font-semibold text-[var(--text)]">Sezon Temaları</h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {SEASONAL_THEME_OPTIONS.map((t) => (
                <button
                  key={t.id}
                  onClick={() => update({ theme: t.id })}
                  className={cn(
                    "flex items-center gap-2 rounded-xl border px-3 py-2.5 text-left text-[12px] font-semibold transition-colors cursor-pointer",
                    settings.theme === t.id
                      ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                      : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text)] hover:bg-[var(--surface-3)]"
                  )}
                >
                  <span
                    className="h-5 w-5 shrink-0 rounded-md border border-white/20"
                    style={{ background: t.swatch }}
                  />
                  <span className="leading-tight">{t.label}</span>
                </button>
              ))}
            </div>
            <ToggleRow
              title="Sezon efektleri (Kar / Işıklar)"
              subtitle="Kapatılırsa yalnızca sezonun sade renk paleti uygulanır"
              checked={settings.seasonal_effects !== false}
              onChange={(v) => update({ seasonal_effects: v })}
            />
          </section>

          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="text-[14px] font-semibold text-[var(--text)]">Stüdyo Pencere Boyutları</h2>
            {(
              [
                ["Görsel Stüdyo", "photo_studio_window_size", settings.photo_studio_window_size || "fullscreen"],
                ["Video Kesme & Stüdyo", "video_studio_window_size", settings.video_studio_window_size || "compact"],
              ] as const
            ).map(([label, field, value]) => (
              <div
                key={field}
                className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5"
              >
                <span className="text-[12.5px] font-medium text-[var(--text)]">{label}</span>
                <div className="grid grid-cols-3 gap-1 rounded-lg border border-[var(--border)] bg-[var(--input)] p-0.5">
                  {(
                    [
                      ["compact", "Kompakt"],
                      ["large", "Büyük"],
                      ["fullscreen", "Tam Ekran"],
                    ] as const
                  ).map(([opt, optLabel]) => (
                    <button
                      key={opt}
                      onClick={() => update({ [field]: opt } as Partial<AppSettingsDTO>)}
                      className={cn(
                        "h-7 rounded-md px-2.5 text-[11.5px] font-semibold whitespace-nowrap cursor-pointer transition-colors",
                        value === opt
                          ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                          : "text-[var(--muted)] hover:text-[var(--text)]"
                      )}
                    >
                      {optLabel}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </section>

          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="text-[14px] font-semibold text-[var(--text)]">Çark Görünümü</h2>
            <div className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5">
              <span className="text-[12.5px] font-medium text-[var(--text)]">Stil</span>
              <div className="grid grid-cols-2 gap-1 rounded-lg border border-[var(--border)] bg-[var(--input)] p-0.5 w-36">
                {[
                  ["glass", "Cam"],
                  ["flat", "Düz"],
                ].map(([val, lbl]) => (
                  <button
                    key={val}
                    onClick={() => update({ wheel_style: val })}
                    className={cn(
                      "h-7 rounded-md text-[12px] font-semibold cursor-pointer",
                      settings.wheel_style === val
                        ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "text-[var(--muted)] hover:text-[var(--text)]"
                    )}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <label className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5">
              <span className="text-[12.5px] font-medium text-[var(--text)]">Çark boyutu</span>
              <div className="flex items-center gap-2.5">
                <input
                  type="range"
                  min={80}
                  max={135}
                  step={5}
                  value={Math.round((settings.wheel_scale || 1) * 100)}
                  onChange={(e) => update({ wheel_scale: Number(e.target.value) / 100 })}
                  className="w-28 accent-[var(--accent)]"
                />
                <span className="w-10 text-right font-mono text-[11.5px] text-[var(--muted)]">
                  %{Math.round((settings.wheel_scale || 1) * 100)}
                </span>
              </div>
            </label>

            <ToggleRow
              title="Sesli geri bildirim"
              subtitle="Çark dilimleri arasında gezerken hafif tık sesi"
              checked={settings.sound_feedback}
              onChange={(v) => update({ sound_feedback: v })}
            />
            {settings.sound_feedback && (
              <label className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2">
                <span className="text-[12px] text-[var(--text-soft)]">Ses seviyesi</span>
                <div className="flex items-center gap-2.5">
                  <input
                    type="range"
                    min={0}
                    max={100}
                    step={5}
                    value={settings.sound_volume ?? 70}
                    onChange={(e) => update({ sound_volume: Number(e.target.value) })}
                    className="w-28 accent-[var(--accent)]"
                  />
                  <span className="w-10 text-right font-mono text-[11.5px] text-[var(--muted)]">
                    %{settings.sound_volume ?? 70}
                  </span>
                </div>
              </label>
            )}
            <ToggleRow
              title="Bırakılan dosyada gerçek önizleme göster"
              subtitle="Görsel, PDF sayfası ve video karesini kartın içinde gösterir"
              checked={settings.show_live_preview ?? true}
              onChange={(v) => update({ show_live_preview: v })}
            />
            <ToggleRow
              title="İşlem bitince mini sonuç kapsülü göster"
              subtitle="Sağ altta boyut değişimi ve Klasörde Aç kısayolu"
              checked={settings.show_result_toast ?? true}
              onChange={(v) => update({ show_result_toast: v })}
            />
          </section>
        </>
      )}

      {/* TAB 3: KISAYOLLAR */}
      {subTab === "kisayollar" && (
        <>
          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <div>
              <h2 className="text-[14px] font-semibold text-[var(--text)]">
                Sürükle-Bırak Çarkını Aç / Kapa
              </h2>
              <p className="mt-0.5 text-[12px] text-[var(--muted)]">
                Butona tıklayıp klavyeden bir tuş ata (ör. F1, F2, F3 veya Alt+W).
              </p>
            </div>

            <div className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5">
              <div className="flex flex-col">
                <span className="text-[12.5px] font-semibold text-[var(--text)]">Genel Kısayol Tuşu</span>
                <span className="text-[11px] text-[var(--muted)]">
                  Sürükle-bırak özelliğini anında açar veya kapatır
                </span>
              </div>
              <button
                onClick={() => setRecordingKey("wheel")}
                className={cn(
                  "min-w-[96px] rounded-lg border px-3 py-1.5 font-mono text-[12.5px] font-bold cursor-pointer",
                  recordingKey === "wheel"
                    ? "border-[var(--warn)]/60 bg-[var(--warn-soft)] text-[var(--warn)]"
                    : "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                )}
              >
                {recordingKey === "wheel" ? "Tuşa bas…" : hotkeyLabel}
              </button>
            </div>

            <ToggleRow
              title="Masaüstü sürükle-bırak çarkı"
              subtitle={
                settings.global_wheel_enabled
                  ? `Şu an Açık · ${hotkeyLabel} ile kapatılabilir`
                  : `Şu an Kapalı · ${hotkeyLabel} ile açılabilir`
              }
              checked={settings.global_wheel_enabled}
              onChange={(v) => update({ global_wheel_enabled: v })}
            />
            <ToggleRow
              title="Çark yalnızca tuşa basılı tutulduğunda açık kalsın"
              subtitle="Kapalıyken alt çarklarda Ctrl tuşuna basınca ana çarka döner; açıkken tuşu bırakınca kapanır."
              checked={Boolean(settings.wheel_hold_to_keep)}
              onChange={(v) => update({ wheel_hold_to_keep: v })}
            />
          </section>

          <section className="card-hi flex flex-col gap-2.5 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="text-[14px] font-semibold text-[var(--text)]">Sürükle-Bırak Tuş Atamaları</h2>
            {(
              [
                ["Araçlar Çarkı", "chord_tools", settings.chord_tools],
                ["Dönüştür Çarkı", "chord_convert", settings.chord_convert],
                ["Dosya İşlemleri", "chord_actions", settings.chord_actions],
              ] as const
            ).map(([label, field, value]) => (
              <div
                key={field}
                className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5"
              >
                <span className="text-[12.5px] font-semibold text-[var(--text)]">{label}</span>
                <select
                  value={value}
                  onChange={(e) => update({ [field]: e.target.value } as Partial<AppSettingsDTO>)}
                  className="h-8 rounded-lg border border-[var(--border-strong)] bg-[var(--input)] px-2.5 font-mono text-[12px] text-[var(--text)] cursor-pointer"
                >
                  {CHORD_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </div>
            ))}

            <ToggleRow
              title="Windows sağ tık menüsü"
              subtitle="Varsayılan kapalı · Explorer içinde hızlı dönüştürme menüsü"
              checked={Boolean(settings.context_menu_enabled)}
              onChange={(v) => update({ context_menu_enabled: v })}
            />
          </section>

          <section className="card-hi flex flex-col gap-2.5 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <div>
              <h2 className="text-[14px] font-semibold text-[var(--text)]">Video Kesme Kısayolları</h2>
              <p className="mt-0.5 text-[12px] text-[var(--muted)]">
                Tek tuş (<span className="font-mono">{trimInLabel}/{trimOutLabel}</span>) fare konumuna, <span className="font-mono">Ctrl+{trimInLabel}/{trimOutLabel}</span> oynatma çizgisine ayarlar.
              </p>
            </div>
            <div className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5">
              <span className="text-[12.5px] font-semibold text-[var(--text)]">Başlangıcı Fare Konumuna Al</span>
              <button
                onClick={() => setRecordingKey("trimIn")}
                className={cn(
                  "min-w-[96px] rounded-lg border px-3 py-1.5 font-mono text-[12.5px] font-bold cursor-pointer",
                  recordingKey === "trimIn"
                    ? "border-[var(--warn)]/60 bg-[var(--warn-soft)] text-[var(--warn)]"
                    : "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                )}
              >
                {recordingKey === "trimIn" ? "Tuşa bas…" : trimInLabel}
              </button>
            </div>
            <div className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5">
              <span className="text-[12.5px] font-semibold text-[var(--text)]">Bitişi Fare Konumuna Al</span>
              <button
                onClick={() => setRecordingKey("trimOut")}
                className={cn(
                  "min-w-[96px] rounded-lg border px-3 py-1.5 font-mono text-[12.5px] font-bold cursor-pointer",
                  recordingKey === "trimOut"
                    ? "border-[var(--warn)]/60 bg-[var(--warn-soft)] text-[var(--warn)]"
                    : "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                )}
              >
                {recordingKey === "trimOut" ? "Tuşa bas…" : trimOutLabel}
              </button>
            </div>
            <div className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3.5 py-2">
              <span className="text-[12px] text-[var(--muted)]">Oynatma Çizgisine Al (Başlangıç / Bitiş)</span>
              <span className="font-mono text-[11.5px] font-semibold text-[var(--text-soft)]">
                Ctrl+{trimInLabel} / Ctrl+{trimOutLabel}
              </span>
            </div>
          </section>
        </>
      )}

      {/* TAB 4: İNDİRMELER */}
      {subTab === "indirmeler" && (
        <>
          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="text-[14px] font-semibold text-[var(--text)]">Klasörleme Kuralı</h2>
            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3">
                <div className="text-[12px] font-semibold text-[var(--text)]">Tekli İndirme</div>
                <div className="mt-0.5 text-[11px] text-[var(--muted)]">Tek dosya veya tek video</div>
                <div className="mt-2 font-mono text-[11px] text-[var(--accent)]">
                  İndirilenler\dosya.mp4
                </div>
              </div>
              <div className="rounded-xl border border-[var(--accent-border)] bg-[var(--bg)] p-3">
                <div className="text-[12px] font-semibold text-[var(--text)]">Toplu / Liste İndirme</div>
                <div className="mt-0.5 text-[11px] text-[var(--muted)]">Playlist veya çoklu gönderi</div>
                <div className="mt-2 font-mono text-[11px] text-[var(--accent)] break-all">
                  İndirilenler\&lt;Liste Adı&gt;\
                </div>
              </div>
            </div>

            <ToggleRow
              title="Toplu indirmeleri kendi klasöründe topla"
              checked={batchFolder}
              onChange={(v) => update({ batch_download_subfolder: v })}
            />
          </section>

          <section className="card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] font-semibold text-[var(--text)]">
                Hızlandırma ve Tarayıcı Köprüsü
              </h2>
              <span
                className={cn(
                  "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium",
                  browserBridge.available
                    ? "bg-[var(--ok-soft)] text-[var(--ok)]"
                    : "bg-[var(--warn-soft)] text-[var(--warn)]"
                )}
              >
                <ShieldCheck className="h-3 w-3" />
                {browserBridge.available ? "Köprü hazır" : "Eksik"}
              </span>
            </div>

            <div className="flex items-center justify-between gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2">
              <span className="truncate font-mono text-[11px] text-[var(--muted)]">
                {settings.web_download_dir}
              </span>
              <button
                onClick={() => bridge?.chooseWebDir()}
                className="inline-flex h-7 shrink-0 items-center gap-1 rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-2 text-[11px] text-[var(--text-soft)] cursor-pointer"
              >
                <FolderOpen className="h-3 w-3" />
                Klasör
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[var(--muted)]">Paralel bağlantı</span>
                <select
                  value={settings.download_connections}
                  onChange={(e) => update({ download_connections: Number(e.target.value) })}
                  className="h-8 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 text-[12px] text-[var(--text)]"
                >
                  {[4, 8, 16, 24, 32].map((n) => (
                    <option key={n} value={n}>
                      {n} parça
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] text-[var(--muted)]">Sosyal medya çerezi</span>
                <select
                  value={settings.web_cookies_browser}
                  onChange={(e) =>
                    update({
                      web_cookies_browser: e.target.value as
                        | "none"
                        | "chrome"
                        | "edge"
                        | "brave"
                        | "firefox",
                    })
                  }
                  className="h-8 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 text-[12px] text-[var(--text)]"
                >
                  <option value="none">Kapalı</option>
                  <option value="chrome">Chrome</option>
                  <option value="edge">Edge</option>
                  <option value="brave">Brave</option>
                  <option value="firefox">Firefox</option>
                </select>
              </label>
            </div>

            <label className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5">
              <div className="flex flex-col">
                <span className="text-[12.5px] font-medium text-[var(--text)]">İndirme hız sınırı</span>
                <span className="text-[11px] text-[var(--muted)]">0 = Sınırsız (MB/sn)</span>
              </div>
              <input
                type="number"
                min={0}
                max={200}
                value={settings.speed_limit_mbps ?? 0}
                onChange={(e) =>
                  update({ speed_limit_mbps: Math.max(0, Math.min(200, Number(e.target.value) || 0)) })
                }
                className="h-8 w-20 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 text-right font-mono text-[12px] text-[var(--text)]"
              />
            </label>

            <ToggleRow
              title={`Otomatik Oyun Modu (${settings.game_mode_limit_mbps} MB/sn)`}
              checked={settings.game_mode_enabled}
              onChange={(v) => bridge?.toggleGameMode(v)}
            />

            <ToggleRow
              title="Biten ZIP dosyalarını güvenli çıkar"
              checked={settings.auto_extract_zip}
              onChange={(v) => update({ auto_extract_zip: v })}
            />

            <div className="flex flex-wrap gap-1.5 pt-1">
              <button
                onClick={() => bridge?.repairBrowserBridge()}
                className="inline-flex h-8 items-center gap-1 rounded-lg bg-[var(--primary-bg)] px-3 text-[11.5px] font-semibold text-[var(--primary-fg)] cursor-pointer"
              >
                <RefreshCw className="h-3 w-3" />
                Köprüyü Onar
              </button>
              <button
                onClick={() => bridge?.openExtensionFolder("chromium")}
                className="inline-flex h-8 items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 text-[11.5px] text-[var(--text-soft)] cursor-pointer"
              >
                Edge / Chrome Eklentisi
              </button>
              <button
                onClick={() => bridge?.openExtensionFolder("firefox")}
                className="inline-flex h-8 items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 text-[11.5px] text-[var(--text-soft)] cursor-pointer"
              >
                Firefox Eklentisi
              </button>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
