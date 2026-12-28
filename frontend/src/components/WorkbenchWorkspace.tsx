import { useEffect, useMemo, useState } from "react";
import {
  ArrowLeftRight,
  ArrowUpRight,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleDot,
  Clipboard,
  Copy,
  Eye,
  EyeOff,
  FolderInput,
  FolderOpen,
  GripVertical,
  Loader2,
  Pause,
  Play,
  Plus,
  Printer,
  Share2,
  SlidersHorizontal,
  Terminal,
  Trash2,
  Wrench,
  X,
} from "lucide-react";
import { cn } from "../lib/utils";
import type {
  AppSettingsDTO,
  FileItemDTO,
  HfStateDTO,
  LibraryEntryDTO,
  EngineDownloadDTO,
  EngineStateDTO,
  QtBridge,
  ToolDTO,
  WebDownloadStateDTO,
  WebProbeDTO,
} from "../types";

const CATEGORY_LABELS: Record<string, string> = {
  image: "Görsel",
  pdf: "PDF Belgesi",
  video: "Video",
  audio: "Ses",
  archive: "Arşiv",
  folder: "Klasör",
  doc: "Belge",
  other: "Dosya",
};

function actionIcon(id: string) {
  switch (id) {
    case "copy":
      return <Copy className="h-3.5 w-3.5" strokeWidth={1.7} />;
    case "move":
      return <FolderInput className="h-3.5 w-3.5" strokeWidth={1.7} />;
    case "copyPath":
      return <Clipboard className="h-3.5 w-3.5" strokeWidth={1.7} />;
    case "terminal":
      return <Terminal className="h-3.5 w-3.5" strokeWidth={1.7} />;
    case "print":
      return <Printer className="h-3.5 w-3.5" strokeWidth={1.7} />;
    default:
      return <Share2 className="h-3.5 w-3.5" strokeWidth={1.7} />;
  }
}

function baseName(fullPath: string): string {
  const parts = fullPath.split(/[\\/]/);
  return parts[parts.length - 1] || fullPath;
}

function fmtBytes(n?: number | null): string {
  if (!n || n <= 0) return "—";
  if (n >= 1024 * 1024 * 1024) return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

function fmtSpeed(bps?: number | null): string {
  if (!bps || bps <= 0) return "—";
  if (bps >= 1024 * 1024) return `${(bps / (1024 * 1024)).toFixed(1)} MB/sn`;
  return `${Math.round(bps / 1024)} KB/sn`;
}

function fmtEta(dl: EngineDownloadDTO): string {
  let sec = dl.etaSeconds;
  if ((sec == null || sec < 0) && dl.size && dl.downloaded >= 0 && dl.speed && dl.speed > 0) {
    sec = Math.max(0, Math.round((dl.size - dl.downloaded) / dl.speed));
  }
  if (sec == null || !Number.isFinite(sec) || sec < 0) return "Hesaplanıyor";
  if (sec === 0) return "Bitti";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")} kaldı`;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")} kaldı`;
}

function ActiveDownloadSection({
  bridge,
  engine,
  webProbe,
  webDownload,
  hf,
  busy,
}: {
  bridge: QtBridge | null;
  engine: EngineStateDTO;
  webProbe: WebProbeDTO;
  webDownload?: WebDownloadStateDTO;
  hf: HfStateDTO;
  busy: boolean;
}) {
  const [webMode, setWebMode] = useState<"photos" | "video" | "audio" | "thumbnail">("video");
  const [webHeight, setWebHeight] = useState<number>(1080);
  const [selectedWebIds, setSelectedWebIds] = useState<number[]>([]);
  const [selectedHfUrls, setSelectedHfUrls] = useState<string[]>([]);

  useEffect(() => {
    const items = webProbe.items || [];
    setSelectedWebIds(items.length > 0 ? items.map((it) => it.id) : []);
    if (webProbe.suggestedMode) {
      setWebMode(webProbe.suggestedMode);
    }
    if (webProbe.availableHeights && webProbe.availableHeights.length > 0) {
      setWebHeight(webProbe.availableHeights[0]);
    }
  }, [webProbe.probeSeq, webProbe.url]);

  useEffect(() => {
    const files = hf.repo?.files || [];
    setSelectedHfUrls(files.filter((f) => f.recommended || f.selected).map((f) => f.url));
  }, [hf.repo?.id]);

  const activeDownloads = engine.downloads.filter(
    (d) =>
      !d.inTrash &&
      (d.status === "downloading" ||
        d.status === "connecting" ||
        d.status === "retrying" ||
        d.status === "processing" ||
        d.status === "queued" ||
        d.status === "paused")
  );

  const showWebProbe = webProbe.loading || Boolean(webProbe.url) || Boolean(webProbe.errorMessage);
  const showHf = hf.loading || Boolean(hf.repo) || Boolean(hf.error);
  const showWebDl = Boolean(webDownload?.active);

  if (activeDownloads.length === 0 && !showWebDl && !showWebProbe && !showHf) {
    return null;
  }

  const hasWebItems = (webProbe.items || []).length > 0;
  const canStartWeb = !busy && (!hasWebItems || selectedWebIds.length > 0);

  return (
    <div className="flex flex-col gap-2.5 shrink-0">
      {/* Live Social / YouTube Media Download Banner */}
      {showWebDl && (
        <section className="flex items-center gap-2.5 rounded-2xl border border-[var(--accent-border)] bg-[var(--accent-soft)] px-4 py-3 text-[12.5px] font-semibold text-[var(--accent)]">
          <Loader2 className="h-4 w-4 animate-spin shrink-0" />
          <span className="truncate">{webDownload?.label || "İndiriliyor…"}</span>
        </section>
      )}

      {/* Active File / Browser Downloads */}
      {activeDownloads.map((dl) => {
        const pct = Math.max(0, Math.min(100, Math.round(typeof dl.percent === "number" ? dl.percent : 0)));
        const isPaused = dl.status === "paused";
        const speedText = isPaused ? "Duraklatıldı" : fmtSpeed(dl.speed);
        const etaText = isPaused ? "Bekliyor" : fmtEta(dl);
        return (
          <section
            key={dl.id}
            className="flex flex-col gap-3 rounded-2xl border border-[var(--accent-border)] bg-[var(--surface)] p-4 shadow-lg"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <div className="truncate text-[14.5px] font-semibold text-[var(--text)]">
                  {dl.fileName || "İndirme"}
                </div>
                <div className="mt-0.5 text-[12px] text-[var(--muted)]">
                  {fmtBytes(dl.downloaded)} / {fmtBytes(dl.size)} · İndirilenler
                </div>
              </div>
              <span className="font-mono text-[20px] font-bold text-[var(--accent)] tabular">
                %{pct}
              </span>
            </div>

            <div className="h-2.5 w-full overflow-hidden rounded-full border border-[var(--border)] bg-[var(--input)]">
              <div
                className="h-full rounded-full bg-[var(--accent)] transition-all duration-200"
                style={{ width: `${Math.max(2, pct)}%` }}
              />
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2">
                <div className="text-[10.5px] text-[var(--muted)]">Anlık Hız</div>
                <div className="font-mono text-[12.5px] font-semibold text-[var(--text)]">{speedText}</div>
              </div>
              <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2">
                <div className="text-[10.5px] text-[var(--muted)]">Kalan Süre</div>
                <div className="font-mono text-[12.5px] font-semibold text-[var(--text)]">{etaText}</div>
              </div>
              <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2">
                <div className="text-[10.5px] text-[var(--muted)]">Kayıt Yeri</div>
                <div className="truncate text-[12.5px] font-semibold text-[var(--text)]">İndirilenler</div>
              </div>
            </div>

            <div className="flex items-center justify-end gap-2">
              <button
                onClick={() =>
                  bridge?.downloadAction(isPaused ? "resume" : "pause", JSON.stringify([dl.id]))
                }
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--surface-2)] px-3 text-[12px] font-semibold text-[var(--text)] hover:bg-[var(--surface-3)] cursor-pointer"
              >
                {isPaused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
                <span>{isPaused ? "Devam Et" : "Duraklat"}</span>
              </button>
              <button
                onClick={() => bridge?.downloadAction("remove", JSON.stringify([dl.id]))}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-transparent px-3 text-[12px] font-semibold text-[var(--danger)] hover:bg-[var(--danger-soft)] cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
                <span>İptal</span>
              </button>
            </div>
          </section>
        );
      })}

      {/* Inline Social / YouTube Probe Card */}
      {showWebProbe && (
        <section className="flex flex-col gap-3 rounded-2xl border border-[var(--accent-border)] bg-[var(--surface)] p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              {webProbe.loading && <Loader2 className="h-4 w-4 animate-spin text-[var(--accent)] shrink-0" />}
              <span className="truncate text-[13.5px] font-semibold text-[var(--text)]">
                {webProbe.loading
                  ? "Bağlantı hazırlanıyor…"
                  : webProbe.title || webProbe.platformLabel || "Medya Bağlantısı"}
              </span>
            </div>
            <button
              onClick={() => bridge?.clearWebProbe()}
              className="text-[11.5px] text-[var(--muted)] hover:text-[var(--text)] cursor-pointer shrink-0"
            >
              Kapat
            </button>
          </div>

          {webProbe.errorMessage && (
            <div className="rounded-lg bg-[var(--danger-soft)] px-3 py-2 text-[12px] text-[var(--danger)]">
              {webProbe.errorMessage}
            </div>
          )}

          {!webProbe.loading && webProbe.url && !webProbe.errorMessage && (
            <>
              {(webProbe.availableModes || []).length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {(webProbe.availableModes || []).map((m) => (
                    <button
                      key={m}
                      onClick={() => setWebMode(m)}
                      className={cn(
                        "rounded-lg border px-2.5 py-1 text-[12px] font-semibold cursor-pointer",
                        webMode === m
                          ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                          : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-soft)]"
                      )}
                    >
                      {m === "photos"
                        ? "Fotoğraf"
                        : m === "video"
                          ? "Video"
                          : m === "audio"
                            ? "MP3 Ses"
                            : "Kapak"}
                    </button>
                  ))}
                </div>
              )}

              {webMode === "video" && (webProbe.availableHeights || []).length > 0 && (
                <select
                  value={webHeight}
                  onChange={(e) => setWebHeight(Number(e.target.value))}
                  className="h-9 rounded-xl border border-[var(--border-strong)] bg-[var(--input)] px-3 text-[12.5px] text-[var(--text)]"
                >
                  {(webProbe.availableHeights || []).map((h) => (
                    <option key={h} value={h}>
                      {h}p
                    </option>
                  ))}
                </select>
              )}

              <div className="flex items-center justify-between gap-2 pt-0.5">
                <span className="text-[11.5px] text-[var(--muted)]">
                  Doğrudan İndirilenler klasörüne kaydedilir
                </span>
                <button
                  disabled={!canStartWeb}
                  onClick={() =>
                    bridge?.downloadWeb(
                      webProbe.url,
                      webMode,
                      webHeight,
                      hasWebItems ? JSON.stringify(selectedWebIds) : undefined
                    )
                  }
                  className="h-9 shrink-0 rounded-xl bg-[var(--accent)] px-4 text-[12.5px] font-bold text-[var(--accent-fg)] disabled:opacity-40 cursor-pointer"
                >
                  İndir
                </button>
              </div>
            </>
          )}
        </section>
      )}

      {/* Inline Hugging Face Repo Card */}
      {showHf && (
        <section className="flex flex-col gap-2.5 rounded-2xl border border-[var(--accent-border)] bg-[var(--surface)] p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              {hf.loading && <Loader2 className="h-4 w-4 animate-spin text-[var(--accent)] shrink-0" />}
              <span className="truncate text-[13.5px] font-semibold text-[var(--text)]">
                {hf.loading ? "Depo taranıyor…" : hf.repo?.id || "Hugging Face"}
              </span>
            </div>
            <button
              onClick={() => bridge?.clearHfRepo()}
              className="text-[11.5px] text-[var(--muted)] hover:text-[var(--text)] cursor-pointer"
            >
              Kapat
            </button>
          </div>

          {hf.error && (
            <div className="text-[12px] text-[var(--danger)]">{hf.error}</div>
          )}

          {hf.repo && (
            <>
              <div className="max-h-36 overflow-y-auto flex flex-col gap-1">
                {hf.repo.files.slice(0, 12).map((f) => {
                  const checked = selectedHfUrls.includes(f.url);
                  return (
                    <button
                      key={f.url}
                      onClick={() =>
                        setSelectedHfUrls((prev) =>
                          prev.includes(f.url) ? prev.filter((x) => x !== f.url) : [...prev, f.url]
                        )
                      }
                      className={cn(
                        "flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-left text-[12px] cursor-pointer",
                        checked
                          ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--text)]"
                          : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--muted)]"
                      )}
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        {checked && <Check className="h-3.5 w-3.5 text-[var(--accent)] shrink-0" />}
                        <span className="truncate">{f.name}</span>
                      </span>
                      <span className="font-mono text-[11px] shrink-0">{fmtBytes(f.size)}</span>
                    </button>
                  );
                })}
              </div>
              <div className="flex justify-end">
                <button
                  disabled={selectedHfUrls.length === 0}
                  onClick={() =>
                    bridge?.downloadHfFiles(
                      JSON.stringify(selectedHfUrls),
                      hf.repo?.subfolder || "model"
                    )
                  }
                  className="h-8 rounded-lg bg-[var(--accent)] px-3.5 text-[12px] font-bold text-[var(--accent-fg)] disabled:opacity-40 cursor-pointer"
                >
                  Seçileni İndir ({selectedHfUrls.length})
                </button>
              </div>
            </>
          )}
        </section>
      )}
    </div>
  );
}

function RecentSection({
  bridge,
  library,
}: {
  bridge: QtBridge | null;
  library: LibraryEntryDTO[];
}) {
  const recent = library.slice(0, 5);
  return (
    <section className="flex flex-col gap-2.5 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4 shrink-0">
      <div className="flex items-center justify-between px-0.5">
        <span className="text-[11.5px] font-semibold uppercase tracking-wider text-[var(--muted)]">
          Son İşlenenler
        </span>
        {recent.length > 0 && (
          <button
            onClick={() => bridge?.setTab("library")}
            className="text-[12px] font-medium text-[var(--muted)] hover:text-[var(--accent)] cursor-pointer"
          >
            Tümünü gör
          </button>
        )}
      </div>

      {recent.length === 0 ? (
        <div className="rounded-xl bg-[var(--surface-2)] px-3.5 py-3.5 text-[12.5px] text-[var(--muted)]">
          Henüz işlenen dosya yok.
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          {recent.map((entry, idx) => {
            const firstOut = entry.outputs[0] || "";
            const name = firstOut ? baseName(firstOut) : entry.operation;
            return (
              <div
                key={`${entry.timestamp}-${idx}`}
                onMouseDown={(e) => {
                  if (!firstOut || e.button !== 0) return;
                  const target = e.target as HTMLElement;
                  if (target.closest("button, select, option, input")) return;
                  const sx = e.clientX;
                  const sy = e.clientY;
                  const onMove = (me: MouseEvent) => {
                    if (Math.hypot(me.clientX - sx, me.clientY - sy) > 6) {
                      window.removeEventListener("mousemove", onMove);
                      window.removeEventListener("mouseup", onUp);
                      bridge?.startFileDrag?.(firstOut, "");
                    }
                  };
                  const onUp = () => {
                    window.removeEventListener("mousemove", onMove);
                    window.removeEventListener("mouseup", onUp);
                  };
                  window.addEventListener("mousemove", onMove);
                  window.addEventListener("mouseup", onUp);
                }}
                className={cn(
                  "flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5 hover:bg-[var(--surface-3)] hover:border-[var(--accent-border)] transition-colors select-none",
                  firstOut && "cursor-grab active:cursor-grabbing"
                )}
                title={firstOut ? "Masaüstüne veya başka uygulamaya sürükle" : undefined}
              >
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[13px] font-semibold text-[var(--text)]">{name}</div>
                  <div className="truncate text-[11.5px] text-[var(--muted)]">{entry.operation}</div>
                </div>
                {firstOut && (
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onMouseDown={(e) => {
                        e.preventDefault();
                        bridge?.startFileDrag?.(firstOut, "");
                      }}
                      className="grid h-8 w-7 place-items-center rounded-lg text-[var(--muted)] hover:bg-[var(--bg)] hover:text-[var(--accent)] cursor-grab active:cursor-grabbing"
                      title="Dışarı sürükle (masaüstü / WhatsApp / Discord)"
                    >
                      <GripVertical className="h-3.5 w-3.5" strokeWidth={1.8} />
                    </button>
                    <button
                      onClick={() => bridge?.revealPath(firstOut)}
                      className="grid h-8 w-8 place-items-center rounded-lg text-[var(--muted)] hover:bg-[var(--bg)] hover:text-[var(--text)] cursor-pointer"
                      title="Klasörde göster"
                    >
                      <FolderOpen className="h-3.5 w-3.5" strokeWidth={1.8} />
                    </button>
                    <button
                      onClick={() => bridge?.sendDownloadToBench(firstOut)}
                      className="grid h-8 w-8 place-items-center rounded-lg text-[var(--muted)] hover:bg-[var(--accent-soft)] hover:text-[var(--accent)] cursor-pointer"
                      title="Tekrar işle"
                    >
                      <ArrowUpRight className="h-3.5 w-3.5" strokeWidth={1.9} />
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

type OpenMenu = "none" | "convert" | "tools" | "actions";

export function WorkbenchWorkspace({
  bridge,
  files,
  convertTargets,
  availableTools,
  fileActions,
  conversionMatrix,
  library,
  engine,
  settings,
  webProbe,
  webDownload,
  hf,
  busy,
}: {
  bridge: QtBridge | null;
  files: FileItemDTO[];
  convertTargets: string[];
  availableTools: ToolDTO[];
  fileActions: ToolDTO[];
  conversionMatrix: Record<string, string[]>;
  library: LibraryEntryDTO[];
  engine: EngineStateDTO;
  settings: AppSettingsDTO;
  webProbe: WebProbeDTO;
  webDownload?: WebDownloadStateDTO;
  hf: HfStateDTO;
  busy: boolean;
}) {
  const [openMenu, setOpenMenu] = useState<OpenMenu>("none");
  const [queueTargets, setQueueTargets] = useState<Record<string, string>>({});
  const [previewOpen, setPreviewOpen] = useState<boolean>(settings.show_live_preview ?? true);
  const [pdfPageIdx, setPdfPageIdx] = useState<number>(0);
  const [pdfPageUrl, setPdfPageUrl] = useState<string>("");

  useEffect(() => {
    setPreviewOpen(settings.show_live_preview ?? true);
  }, [settings.show_live_preview]);

  const primaryPath = files[0]?.path || "";
  useEffect(() => {
    setPdfPageIdx(0);
    setPdfPageUrl("");
  }, [primaryPath]);

  const togglePreview = () => {
    const next = !previewOpen;
    setPreviewOpen(next);
    bridge?.saveSettings(JSON.stringify({ show_live_preview: next }));
    if (next && primaryCat === "pdf" && primaryPath && !files[0]?.previewDataUrl) {
      bridge?.getPdfPagePreview?.(primaryPath, pdfPageIdx, (url) => {
        if (url) setPdfPageUrl(url);
      });
    }
  };

  const changePdfPage = (delta: number) => {
    const total = Math.max(1, files[0]?.pageCount || 1);
    const next = Math.max(0, Math.min(total - 1, pdfPageIdx + delta));
    if (next === pdfPageIdx) return;
    setPdfPageIdx(next);
    bridge?.getPdfPagePreview?.(primaryPath, next, (url) => {
      if (url) setPdfPageUrl(url);
    });
  };

  const pathsJson = useMemo(() => JSON.stringify(files.map((f) => f.path)), [files]);
  const visibleActions = useMemo(
    () => fileActions.filter((a) => a.id !== "float"),
    [fileActions]
  );

  const primaryCat = files[0]?.category || "";
  const canPreview = ["image", "pdf", "video"].includes(primaryCat);
  const activePreviewUrl = pdfPageUrl || files[0]?.previewDataUrl || "";
  const showPreview = previewOpen && canPreview && Boolean(activePreviewUrl);
  const pdfTotalPages = primaryCat === "pdf" ? Math.max(1, files[0]?.pageCount || 1) : 1;

  const recipeItems = useMemo(() => {
    if (files.length === 0) return [];
    if (primaryCat === "image") {
      return [
        { id: "nobg", label: "Arka Planı Sil" },
        { id: "upscale_2x", label: "2× Büyüt" },
        { id: "png_compress", label: "PNG + Sıkıştır" },
        { id: "ocr", label: "Metin Oku" },
      ];
    }
    if (primaryCat === "video") {
      return [
        { id: "discord_10mb", label: "Discord (<10 MB)" },
        { id: "whatsapp_25mb", label: "WhatsApp (<25 MB)" },
        { id: "shorts_916", label: "9:16 Shorts" },
      ];
    }
    if (primaryCat === "folder") {
      return [{ id: "zip_folder", label: "ZIP Oluştur" }];
    }
    return [];
  }, [files.length, primaryCat]);

  const queueItems = useMemo(
    () =>
      files
        .map((f) => ({ path: f.path, format: queueTargets[f.path] || "" }))
        .filter((it) => Boolean(it.format)),
    [files, queueTargets]
  );

  const detectedBadge = useMemo(() => {
    if (files.length === 0) return "";
    const cats = new Set(files.map((f) => f.category || "other"));
    if (cats.size === 1) {
      const only = files[0];
      const label = CATEGORY_LABELS[only.category] || "Dosya";
      const ext = only.ext ? only.ext.toUpperCase() : "";
      return files.length > 1
        ? `${files.length} ${label}${ext ? ` · ${ext}` : ""}`
        : `${label}${ext ? ` · ${ext}` : ""}`;
    }
    return `${files.length} Karışık Dosya`;
  }, [files]);

  const quickFormats = convertTargets.slice(0, 4);
  const extraFormats = convertTargets.slice(4);

  const inlineDownloads = (
    <ActiveDownloadSection
      bridge={bridge}
      engine={engine}
      webProbe={webProbe}
      webDownload={webDownload}
      hf={hf}
      busy={busy}
    />
  );

  if (files.length === 0) {
    return (
      <div className="flex h-full flex-col gap-4 overflow-y-auto pr-0.5">
        {inlineDownloads}

        {/* Spacious Single-Column Drop Card */}
        <button
          type="button"
          onClick={() => bridge?.chooseFiles()}
          className="dot-well flex min-h-[290px] flex-1 flex-col items-center justify-center gap-4 rounded-2xl border border-dashed border-[var(--border-strong)] px-8 py-10 text-center transition-colors hover:border-[var(--accent-border)] cursor-pointer"
        >
          <svg viewBox="0 0 64 64" className="h-14 w-14 shrink-0" fill="none" aria-hidden="true">
            <path d="M15.5 24.5C19.2 14.8 29.5 9.8 39.8 12.6C47.2 14.6 52.6 20.6 54.2 28.2" stroke="var(--accent-hover)" strokeWidth="6.8" strokeLinecap="round" />
            <path d="M46.5 20.2L58.5 29L47.8 32L51.6 24.6L46.5 20.2Z" fill="var(--accent-hover)" />
            <path d="M45.5 13L53.8 11L48.8 18.4Z" fill="var(--accent)" />
            <circle cx="51" cy="26.5" r="1.7" fill="var(--bg)" />
            <path d="M48.5 39.5C44.8 49.2 34.5 54.2 24.2 51.4C16.8 49.4 11.4 43.4 9.8 35.8" stroke="#2563EB" strokeWidth="6.8" strokeLinecap="round" />
            <path d="M17.5 43.8L5.5 35L16.2 32L12.4 39.4L17.5 43.8Z" fill="var(--accent)" />
            <path d="M18.5 51L10.2 53L15.2 45.6Z" fill="#2563EB" />
          </svg>

          <div className="space-y-1.5">
            <h1 className="text-[20px] font-semibold tracking-tight text-[var(--text)]">
              Bir dosya bırak veya <span className="font-mono text-[16px] text-[var(--text-soft)]">Ctrl+V</span> ile yapıştır
            </h1>
            <p className="mx-auto max-w-[400px] text-[13.5px] text-[var(--muted)] leading-relaxed">
              Görsel, PDF, video, ses veya bağlantı bırak. Araçlar dosya türüne göre otomatik açılır.
            </p>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-2.5 pt-1">
            <span className="inline-flex h-10 items-center gap-2 rounded-xl bg-[var(--primary-bg)] px-5 text-[13px] font-bold text-[var(--primary-fg)]">
              <Plus className="h-4 w-4" strokeWidth={2.2} />
              Dosya Seç
            </span>
            <span
              role="button"
              tabIndex={0}
              onClick={(e) => {
                e.stopPropagation();
                bridge?.pasteClipboard();
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.stopPropagation();
                  bridge?.pasteClipboard();
                }
              }}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-2)] px-4 text-[13px] font-medium text-[var(--text-soft)] hover:bg-[var(--surface-3)]"
            >
              <Clipboard className="h-4 w-4" strokeWidth={1.7} />
              Panodan Al
            </span>
          </div>

          <div className="flex flex-wrap justify-center gap-1.5 pt-1">
            {["JPG / PNG / WEBP", "PDF", "MP4 / MKV / GIF", "MP3 / WAV", "ZIP"].map((label) => (
              <span
                key={label}
                className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 text-[11px] font-semibold text-[var(--muted)]"
              >
                {label}
              </span>
            ))}
          </div>
        </button>

        <RecentSection bridge={bridge} library={library} />
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col gap-3.5 overflow-y-auto pr-0.5 pb-1">
      {inlineDownloads}

      {/* Loaded File Hero Card */}
      <section className="dot-well card-hi flex flex-col gap-3 rounded-2xl border border-[var(--border-strong)] p-4 shrink-0">
        {showPreview && (
          <div className="relative flex max-h-[210px] w-full items-center justify-center overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg)]">
            <img
              src={activePreviewUrl}
              alt={files[0].name}
              draggable={false}
              className="max-h-[206px] w-auto object-contain select-none"
            />
            {pdfTotalPages > 1 && (
              <div className="absolute bottom-2 left-1/2 flex -translate-x-1/2 items-center gap-1.5 rounded-lg border border-white/15 bg-black/65 px-2 py-1 text-[11px] font-medium text-white backdrop-blur-md">
                <button
                  type="button"
                  disabled={pdfPageIdx <= 0}
                  onClick={() => changePdfPage(-1)}
                  className="grid h-5 w-5 place-items-center rounded hover:bg-white/15 disabled:opacity-35 cursor-pointer"
                  title="Önceki sayfa"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </button>
                <span className="font-mono tabular px-1">
                  {pdfPageIdx + 1} / {pdfTotalPages}
                </span>
                <button
                  type="button"
                  disabled={pdfPageIdx >= pdfTotalPages - 1}
                  onClick={() => changePdfPage(1)}
                  className="grid h-5 w-5 place-items-center rounded hover:bg-white/15 disabled:opacity-35 cursor-pointer"
                  title="Sonraki sayfa"
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>
        )}

        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1 space-y-1">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--accent)]">
              <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
              {detectedBadge}
            </span>
            <div className="truncate text-[16px] font-semibold text-[var(--text)]">
              {files.length === 1 ? files[0].name : `${files[0].name} +${files.length - 1} dosya`}
            </div>
            <div className="font-mono text-[11.5px] text-[var(--muted)]">
              {files.length === 1 ? `${files[0].sizeText} · ${files[0].folder}` : `${files.length} dosya seçili`}
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {canPreview && (
              <button
                type="button"
                onClick={togglePreview}
                className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 text-[11.5px] font-medium text-[var(--text-soft)] hover:border-[var(--accent-border)] hover:text-[var(--accent)] cursor-pointer"
                title={showPreview ? "Önizlemeyi gizle" : "Önizlemeyi göster"}
              >
                {showPreview ? <EyeOff className="h-3.5 w-3.5" strokeWidth={1.9} /> : <Eye className="h-3.5 w-3.5" strokeWidth={1.9} />}
                <span>{showPreview ? "Gizle" : "Önizleme"}</span>
              </button>
            )}
            <button
              onClick={() => bridge?.openWheel("tools")}
              disabled={busy}
              className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2.5 text-[11.5px] font-semibold text-[var(--accent)] hover:bg-[var(--accent)] hover:text-[var(--accent-fg)] disabled:opacity-40 transition-colors cursor-pointer"
            >
              <CircleDot className="h-3.5 w-3.5" strokeWidth={2} />
              <span>Çarkı Aç</span>
            </button>
            <button
              onClick={() => {
                setOpenMenu("none");
                setQueueTargets({});
                bridge?.clearFiles();
              }}
              className="inline-flex h-8 shrink-0 items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 text-[11.5px] font-medium text-[var(--muted)] hover:text-[var(--danger)] cursor-pointer"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Temizle
            </button>
          </div>
        </div>

        {/* Resimli Akıllı Kuyruk (Smart Queue) */}
        <div className="flex flex-col gap-1.5">
          {files.map((f) => {
            const rowTargets = conversionMatrix[f.ext] || [];
            return (
              <div
                key={f.path}
                onMouseDown={(e) => {
                  if (e.button !== 0) return;
                  const target = e.target as HTMLElement;
                  if (target.closest("button, select, option, input")) return;
                  const sx = e.clientX;
                  const sy = e.clientY;
                  const onMove = (me: MouseEvent) => {
                    if (Math.hypot(me.clientX - sx, me.clientY - sy) > 6) {
                      window.removeEventListener("mousemove", onMove);
                      window.removeEventListener("mouseup", onUp);
                      bridge?.startFileDrag?.(f.path, queueTargets[f.path] || "");
                    }
                  };
                  const onUp = () => {
                    window.removeEventListener("mousemove", onMove);
                    window.removeEventListener("mouseup", onUp);
                  };
                  window.addEventListener("mousemove", onMove);
                  window.addEventListener("mouseup", onUp);
                }}
                className="flex items-center gap-2.5 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2 cursor-grab active:cursor-grabbing select-none hover:border-[var(--accent-border)] transition-colors"
                title="Dışarı sürükleyip bırakabilirsin (format seçiliyse dönüştürüp sürükler)"
              >
                {f.previewDataUrl ? (
                  <img
                    src={f.previewDataUrl}
                    alt=""
                    draggable={false}
                    className="h-9 w-9 shrink-0 rounded-lg border border-[var(--border)] bg-[var(--bg)] object-cover select-none"
                  />
                ) : (
                  <div className="grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-[var(--border)] bg-[var(--bg)] font-mono text-[10px] font-bold text-[var(--text-soft)]">
                    {(f.ext || "DOS").toUpperCase().slice(0, 4)}
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[12.5px] font-semibold text-[var(--text)]">{f.name}</div>
                  <div className="font-mono text-[10.5px] text-[var(--muted)]">{f.sizeText}</div>
                </div>
                <button
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    bridge?.startFileDrag?.(f.path, queueTargets[f.path] || "");
                  }}
                  className="grid h-8 w-7 shrink-0 place-items-center rounded-lg border border-[var(--border)] bg-[var(--bg)] text-[var(--muted)] hover:border-[var(--accent-border)] hover:text-[var(--accent)] cursor-grab active:cursor-grabbing"
                  title="Dışarı sürükle (seçili format varsa dönüştürerek sürükler)"
                >
                  <GripVertical className="h-3.5 w-3.5" />
                </button>
                {rowTargets.length > 0 && (
                  <select
                    value={queueTargets[f.path] || ""}
                    onChange={(e) =>
                      setQueueTargets((prev) => ({ ...prev, [f.path]: e.target.value }))
                    }
                    className="h-8 shrink-0 rounded-lg border border-[var(--border-strong)] bg-[var(--input)] px-2 font-mono text-[11px] font-semibold text-[var(--text)] cursor-pointer"
                    title="Hedef format seç"
                  >
                    <option value="">Format…</option>
                    {rowTargets.map((fmt) => (
                      <option key={fmt} value={fmt}>
                        → {fmt.toUpperCase()}
                      </option>
                    ))}
                  </select>
                )}
                <button
                  onClick={() => bridge?.removeFile(f.path)}
                  className="grid h-7 w-7 shrink-0 place-items-center rounded-lg text-[var(--muted)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                  title="Kaldır"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
          <div className="flex items-center justify-between gap-2 pt-0.5">
            <button
              onClick={() => bridge?.chooseFiles()}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 text-[11.5px] font-medium text-[var(--text-soft)] hover:border-[var(--accent-border)] cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" />
              Dosya Ekle
            </button>
            {queueItems.length > 0 && (
              <button
                disabled={busy}
                onClick={() => bridge?.runBatchConvert(JSON.stringify(queueItems))}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3.5 text-[12px] font-bold text-[var(--accent-fg)] disabled:opacity-40 cursor-pointer"
              >
                Tümünü Başlat ({queueItems.length})
              </button>
            )}
          </div>
        </div>

        {/* Hızlı Otomasyon (Tek Tık Tarifler) */}
        {recipeItems.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 border-t border-[var(--border)] pt-2.5">
            <span className="mr-1 text-[10.5px] font-semibold uppercase tracking-wider text-[var(--muted)]">
              Tek Tık:
            </span>
            {recipeItems.map((r) => (
              <button
                key={r.id}
                disabled={busy}
                onClick={() => bridge?.runRecipe(r.id, pathsJson)}
                className="h-7 rounded-lg border border-[var(--border-strong)] bg-[var(--surface-2)] px-2.5 text-[11.5px] font-semibold text-[var(--text-soft)] hover:border-[var(--accent-border)] hover:text-[var(--accent)] disabled:opacity-40 cursor-pointer"
              >
                {r.label}
              </button>
            ))}
          </div>
        )}
      </section>

      {/* 3 Clean Action Boxes */}
      <div className="grid grid-cols-3 gap-2.5 shrink-0">
        <button
          onClick={() => setOpenMenu(openMenu === "convert" ? "none" : "convert")}
          className={cn(
            "flex flex-col items-start gap-1 rounded-xl border p-3.5 text-left transition-colors cursor-pointer",
            openMenu === "convert"
              ? "border-[var(--accent-border)] bg-[var(--surface-2)]"
              : "border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-2)]"
          )}
        >
          <ArrowLeftRight className="h-4 w-4 text-[var(--accent)]" strokeWidth={1.9} />
          <span className="text-[13px] font-semibold text-[var(--text)]">Dönüştür</span>
          <span className="text-[11px] text-[var(--muted)]">{convertTargets.length} format</span>
        </button>

        <button
          onClick={() => setOpenMenu(openMenu === "tools" ? "none" : "tools")}
          className={cn(
            "flex flex-col items-start gap-1 rounded-xl border p-3.5 text-left transition-colors cursor-pointer",
            openMenu === "tools"
              ? "border-[var(--accent-border)] bg-[var(--surface-2)]"
              : "border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-2)]"
          )}
        >
          <SlidersHorizontal className="h-4 w-4 text-[var(--accent)]" strokeWidth={1.9} />
          <span className="text-[13px] font-semibold text-[var(--text)]">İnce Ayar</span>
          <span className="text-[11px] text-[var(--muted)]">{availableTools.length} araç</span>
        </button>

        <button
          onClick={() => setOpenMenu(openMenu === "actions" ? "none" : "actions")}
          className={cn(
            "flex flex-col items-start gap-1 rounded-xl border p-3.5 text-left transition-colors cursor-pointer",
            openMenu === "actions"
              ? "border-[var(--accent-border)] bg-[var(--surface-2)]"
              : "border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-2)]"
          )}
        >
          <Share2 className="h-4 w-4 text-[var(--accent)]" strokeWidth={1.9} />
          <span className="text-[13px] font-semibold text-[var(--text)]">Taşı & Paylaş</span>
          <span className="text-[11px] text-[var(--muted)]">{visibleActions.length} işlem</span>
        </button>
      </div>

      {/* Expandable Menu Panel for Selected Box */}
      {openMenu === "tools" && (
        <section className="rounded-2xl border border-[var(--border-strong)] bg-[var(--surface)] p-3.5 shrink-0">
          <div className="mb-2.5 flex items-center gap-1.5 text-[12px] font-semibold text-[var(--text-soft)]">
            <Wrench className="h-3.5 w-3.5 text-[var(--accent)]" />
            Uyumlu Araçlar
          </div>
          {availableTools.length === 0 ? (
            <p className="text-[12px] text-[var(--muted)]">Bu dosya için özel araç yok.</p>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              {availableTools.map((tool) => (
                <button
                  key={tool.id}
                  disabled={busy}
                  onClick={() => bridge?.runTool(tool.id, pathsJson)}
                  className="h-10 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3 text-left text-[12.5px] font-medium text-[var(--text)] hover:border-[var(--accent-border)] hover:text-[var(--accent)] disabled:opacity-40 cursor-pointer truncate"
                >
                  {tool.label}
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {openMenu === "actions" && (
        <section className="rounded-2xl border border-[var(--border-strong)] bg-[var(--surface)] p-3.5 shrink-0">
          <div className="flex flex-wrap gap-2">
            {visibleActions.map((act) => (
              <button
                key={act.id}
                disabled={busy}
                onClick={() => bridge?.runFileAction(act.id, pathsJson)}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3 text-[12px] text-[var(--text-soft)] hover:border-[var(--border-strong)] hover:text-[var(--text)] disabled:opacity-40 cursor-pointer"
              >
                {actionIcon(act.id)}
                <span>{act.label}</span>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Quick Convert Strip */}
      {convertTargets.length > 0 && (
        <section className="flex flex-col gap-2.5 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-3.5 shrink-0">
          <div className="text-[11.5px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            Hızlı Dönüştür
          </div>
          <div className="flex flex-wrap gap-2">
            {quickFormats.map((fmt) => (
              <button
                key={fmt}
                disabled={busy}
                onClick={() => bridge?.runConvert(fmt, pathsJson)}
                className="h-10 min-w-[74px] flex-1 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-2)] px-3 font-mono text-[12.5px] font-bold text-[var(--text)] hover:border-[var(--accent)] hover:bg-[var(--accent-soft)] hover:text-[var(--accent)] disabled:opacity-40 transition-colors cursor-pointer"
              >
                {fmt.toUpperCase()}
              </button>
            ))}
            {extraFormats.length > 0 && (
              <button
                onClick={() => setOpenMenu(openMenu === "convert" ? "none" : "convert")}
                className="inline-flex h-10 items-center gap-1 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-3 text-[12px] font-medium text-[var(--muted)] hover:text-[var(--text)] cursor-pointer"
              >
                <span>+{extraFormats.length}</span>
                <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", openMenu === "convert" && "rotate-180")} />
              </button>
            )}
          </div>
          {openMenu === "convert" && extraFormats.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-2 border-t border-[var(--border)]">
              {extraFormats.map((fmt) => (
                <button
                  key={fmt}
                  disabled={busy}
                  onClick={() => bridge?.runConvert(fmt, pathsJson)}
                  className="h-8 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 font-mono text-[11.5px] font-semibold text-[var(--text-soft)] hover:border-[var(--accent-border)] hover:text-[var(--accent)] disabled:opacity-40 cursor-pointer"
                >
                  {fmt.toUpperCase()}
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      <RecentSection bridge={bridge} library={library} />
    </div>
  );
}
