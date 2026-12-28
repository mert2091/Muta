import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Check,
  Clipboard,
  Download,
  FolderOpen,
  Layers,
  ListPlus,
  Loader2,
  Pause,
  Play,
  Search,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { cn } from "../lib/utils";
import type {
  AppSettingsDTO,
  HfStateDTO,
  EngineDownloadDTO,
  EngineStateDTO,
  QtBridge,
  ShaResultDTO,
  WebProbeDTO,
} from "../types";

type FilterKind = "all" | "active" | "completed" | "paused" | "failed";

function fmtBytes(bytes?: number | null): string {
  if (!bytes || bytes <= 0) return "—";
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${bytes} B`;
}

function fmtSpeed(bps?: number | null): string {
  if (!bps || bps <= 0) return "—";
  if (bps >= 1024 * 1024) return `${(bps / (1024 * 1024)).toFixed(1)} MB/sn`;
  return `${Math.round(bps / 1024)} KB/sn`;
}

function fmtEta(sec?: number | null): string {
  if (!sec || sec <= 0) return "";
  if (sec < 60) return `${Math.round(sec)} sn`;
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  if (m < 60) return `${m} dk ${s} sn`;
  const h = Math.floor(m / 60);
  return `${h} sa ${m % 60} dk`;
}

function statusBadge(status: string): { label: string; cls: string } {
  switch (status) {
    case "downloading":
    case "connecting":
    case "retrying":
    case "processing":
      return { label: "İndiriliyor", cls: "bg-[var(--accent-soft)] text-[var(--accent)]" };
    case "completed":
      return { label: "Tamamlandı", cls: "bg-[var(--ok-soft)] text-[var(--ok)]" };
    case "paused":
    case "idle":
      return { label: "Duraklatıldı", cls: "bg-[var(--warn-soft)] text-[var(--warn)]" };
    case "queued":
      return { label: "Sırada", cls: "bg-[var(--surface-3)] text-[var(--text-soft)]" };
    case "failed":
    case "error":
      return { label: "Hata", cls: "bg-[var(--danger-soft)] text-[var(--danger)]" };
    default:
      return { label: status || "Hazır", cls: "bg-[var(--surface-3)] text-[var(--muted)]" };
  }
}

function isActiveStatus(s: string): boolean {
  return s === "downloading" || s === "connecting" || s === "retrying" || s === "processing" || s === "queued";
}

function kindLabel(kind: string, url: string): string {
  const low = (url || "").toLowerCase();
  if (kind === "torrent" || low.startsWith("magnet:")) return "Torrent";
  if (kind === "video" || low.includes("youtube.com") || low.includes("youtu.be")) return "Video";
  if (low.includes("huggingface.co") || low.includes("hf-mirror.com")) return "Model";
  return "Dosya · 32x";
}

export function DownloadsWorkspace({
  bridge,
  engine,
  settings,
  webProbe,
  hf,
  shaResult,
}: {
  bridge: QtBridge | null;
  engine: EngineStateDTO;
  settings: AppSettingsDTO;
  webProbe: WebProbeDTO;
  hf: HfStateDTO;
  shaResult: ShaResultDTO | null;
}) {
  const [url, setUrl] = useState("");
  const [filter, setFilter] = useState<FilterKind>("all");
  const [search, setSearch] = useState("");
  const [showBatch, setShowBatch] = useState(false);
  const [batchText, setBatchText] = useState("");

  // Social media inline selection state
  const [socialMode, setSocialMode] = useState<"photos" | "video" | "audio" | "thumbnail">("photos");
  const [socialHeight, setSocialHeight] = useState<number>(1080);
  const [socialSelectedIds, setSocialSelectedIds] = useState<number[]>([]);
  const [lastProbeSeq, setLastProbeSeq] = useState(0);

  // Hugging Face inline selection state
  const [hfSelected, setHfSelected] = useState<Set<string>>(new Set());

  useEffect(() => {
    const seq = webProbe.probeSeq || 0;
    if (seq > 0 && seq !== lastProbeSeq) {
      setLastProbeSeq(seq);
      const modes = webProbe.availableModes && webProbe.availableModes.length > 0 ? webProbe.availableModes : ["photos", "video", "audio", "thumbnail"];
      setSocialMode((webProbe.suggestedMode && modes.includes(webProbe.suggestedMode) ? webProbe.suggestedMode : modes[0]) as "photos" | "video" | "audio" | "thumbnail");
      if (webProbe.availableHeights && webProbe.availableHeights.length > 0) {
        setSocialHeight(webProbe.availableHeights[0]);
      }
      if (webProbe.items && webProbe.items.length > 0) {
        setSocialSelectedIds(webProbe.items.map((it) => it.id));
      } else {
        setSocialSelectedIds([]);
      }
    }
  }, [webProbe.probeSeq]);

  useEffect(() => {
    if (hf.repo?.files) {
      const next = new Set<string>();
      for (const f of hf.repo.files) {
        if (f.recommended) next.add(f.url);
      }
      setHfSelected(next);
    }
  }, [hf.repo?.id]);

  const handleSubmit = () => {
    const clean = url.trim();
    if (!clean) return;
    bridge?.submitSmartUrl(clean);
  };

  const handlePaste = () => {
    bridge?.pasteWebLink((text) => {
      if (text) {
        setUrl(text);
        bridge?.submitSmartUrl(text);
      }
    });
  };

  const handleAddBatch = () => {
    const lines = batchText
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l.length > 0);
    if (lines.length === 0) return;
    bridge?.addDownloadBatch(JSON.stringify(lines));
    setBatchText("");
    setShowBatch(false);
  };

  const filteredDownloads = useMemo(() => {
    const q = search.trim().toLowerCase();
    return engine.downloads.filter((item: EngineDownloadDTO) => {
      const st = item.status || "";
      if (filter === "active" && !isActiveStatus(st)) return false;
      if (filter === "completed" && st !== "completed") return false;
      if (filter === "paused" && st !== "paused" && st !== "idle") return false;
      if (filter === "failed" && st !== "failed" && st !== "error") return false;
      if (q && !item.fileName.toLowerCase().includes(q) && !item.url.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [engine.downloads, filter, search]);

  const counts = useMemo(() => {
    let active = 0;
    let completed = 0;
    let paused = 0;
    let failed = 0;
    for (const d of engine.downloads) {
      const st = d.status || "";
      if (isActiveStatus(st)) active++;
      else if (st === "completed") completed++;
      else if (st === "paused" || st === "idle") paused++;
      else if (st === "failed" || st === "error") failed++;
    }
    return { all: engine.downloads.length, active, completed, paused, failed };
  }, [engine.downloads]);

  const showSocialCard =
    webProbe.loading ||
    Boolean(webProbe.errorTitle) ||
    (webProbe.probeSeq || 0) > 0;

  return (
    <div className="flex h-full flex-col gap-4 overflow-hidden">
      {/* Header + Smart URL Bar */}
      <div className="flex flex-col gap-3 shrink-0">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-[20px] font-semibold tracking-tight text-[var(--text)]">İndirmeler</h1>
            <p className="text-[13px] text-[var(--muted)]">
              Dosya, YouTube, Instagram, torrent ve Hugging Face bağlantıları için tek çubuk
            </p>
          </div>

          <div className="flex items-center gap-2">
            <label className="flex items-center gap-2 text-[12.5px] text-[var(--muted)]">
              <span>Hız sınırı</span>
              <select
                value={settings.speed_limit_mbps}
                onChange={(e) => bridge?.setSpeedLimitMbps(Number(e.target.value))}
                className="h-8 rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 text-[12.5px] text-[var(--text)] focus:border-[var(--accent)] focus:outline-none cursor-pointer"
              >
                <option value={0}>Sınırsız</option>
                <option value={25}>25 MB/sn</option>
                <option value={10}>10 MB/sn</option>
                <option value={5}>5 MB/sn</option>
                <option value={2}>2 MB/sn</option>
              </select>
            </label>
            <button
              onClick={() => setShowBatch((v) => !v)}
              className={cn(
                "flex h-8 items-center gap-1.5 rounded-lg border px-3 text-[12.5px] font-medium transition-colors cursor-pointer",
                showBatch
                  ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                  : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-soft)] hover:bg-[var(--surface-2)]"
              )}
            >
              <ListPlus className="h-4 w-4" strokeWidth={1.6} />
              Toplu link
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="relative flex-1">
            <input
              type="text"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") handleSubmit();
              }}
              placeholder="https://... , magnet:... veya hf:Qwen/Qwen2.5-7B-Instruct-GGUF"
              className="h-10 w-full rounded-xl border border-[var(--border-strong)] bg-[var(--input)] pl-3.5 pr-10 text-[13.5px] text-[var(--text)] placeholder:text-[var(--muted)] focus:border-[var(--accent)] focus:outline-none"
            />
            {url && (
              <button
                onClick={() => setUrl("")}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 grid h-6 w-6 place-items-center rounded text-[var(--muted)] hover:text-[var(--text)] cursor-pointer"
                title="Temizle"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
          <button
            onClick={handlePaste}
            className="flex h-10 items-center gap-1.5 rounded-xl border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-[13px] font-medium text-[var(--text-soft)] hover:bg-[var(--surface-2)] transition-colors cursor-pointer"
          >
            <Clipboard className="h-4 w-4" strokeWidth={1.6} />
            Yapıştır
          </button>
          <button
            onClick={handleSubmit}
            className="flex h-10 items-center gap-1.5 rounded-xl bg-[var(--primary-bg)] px-4 text-[13px] font-medium text-[var(--primary-fg)] hover:opacity-90 transition-opacity cursor-pointer"
          >
            <Download className="h-4 w-4" strokeWidth={1.7} />
            İndir
          </button>
        </div>

        {/* Inline download engine status notice if still booting */}
        {!engine.ready && (
          <div className="flex items-center gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2 text-[12.5px] text-[var(--muted)]">
            {engine.starting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin text-[var(--accent)]" />
                <span>Muta 32x indirme motoru arka planda başlatılıyor…</span>
              </>
            ) : (
              <>
                <AlertCircle className="h-4 w-4 text-[var(--warn)]" />
                <span>{engine.error || "İndirme motoru henüz hazır değil."}</span>
              </>
            )}
          </div>
        )}

        {/* Inline Bulk Link Drawer */}
        {showBatch && (
          <div className="flex flex-col gap-2.5 rounded-xl border border-[var(--border-strong)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between">
              <span className="text-[13px] font-medium text-[var(--text)]">Toplu link ekle (her satıra bir adres)</span>
              <button
                onClick={() => setShowBatch(false)}
                className="text-[var(--muted)] hover:text-[var(--text)] cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <textarea
              value={batchText}
              onChange={(e) => setBatchText(e.target.value)}
              rows={4}
              placeholder={"https://ornek.com/dosya1.zip\nhttps://ornek.com/dosya2.iso"}
              className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--input)] p-3 font-mono text-[12px] text-[var(--text)] placeholder:text-[var(--muted)] focus:border-[var(--accent)] focus:outline-none"
            />
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setShowBatch(false)}
                className="h-8 rounded-lg border border-[var(--border-strong)] bg-[var(--surface-2)] px-3 text-[12.5px] text-[var(--text-soft)] hover:bg-[var(--surface-3)] cursor-pointer"
              >
                Vazgeç
              </button>
              <button
                onClick={handleAddBatch}
                className="h-8 rounded-lg bg-[var(--primary-bg)] px-3.5 text-[12.5px] font-medium text-[var(--primary-fg)] hover:opacity-90 cursor-pointer"
              >
                Kuyruğa ekle
              </button>
            </div>
          </div>
        )}

        {/* Inline SHA-256 verification result banner */}
        {shaResult && (
          <div
            className={cn(
              "flex items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 text-[12.5px]",
              shaResult.matched === true
                ? "border-[var(--ok)]/40 bg-[var(--ok-soft)] text-[var(--ok)]"
                : shaResult.matched === false
                  ? "border-[var(--danger)]/40 bg-[var(--danger-soft)] text-[var(--danger)]"
                  : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-soft)]"
            )}
          >
            <div className="flex items-center gap-2 min-w-0">
              <ShieldCheck className="h-4 w-4 shrink-0" />
              <span className="truncate font-mono text-[12px]">
                SHA-256: {shaResult.sha256}
                {shaResult.matched === true ? " (Eşleşti)" : shaResult.matched === false ? " (Uyuşmadı)" : ""}
              </span>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={() => bridge?.copyText(shaResult.sha256)}
                className="text-[12px] underline cursor-pointer"
              >
                Kopyala
              </button>
              <button
                onClick={() => bridge?.clearShaResult()}
                className="hover:opacity-75 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* Inline Social Media Picker (Instagram / TikTok / X / Pinterest / Reddit) */}
        {showSocialCard && (
          <div className="flex flex-col gap-3 rounded-xl border border-[var(--border-strong)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="text-[13.5px] font-semibold text-[var(--text)] truncate">
                  {webProbe.loading
                    ? "Sosyal medya gönderisi taranıyor…"
                    : webProbe.errorTitle || webProbe.platformLabel || "Medya seçici"}
                </div>
                <div className="text-[12.5px] text-[var(--muted)] truncate">
                  {webProbe.errorMessage || webProbe.text}
                </div>
              </div>
              <button
                onClick={() => bridge?.clearWebProbe()}
                className="grid h-7 w-7 shrink-0 place-items-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {!webProbe.loading && !webProbe.errorTitle && (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {(webProbe.availableModes?.length ? webProbe.availableModes : ["photos", "video", "audio", "thumbnail"]).map((m) => (
                      <button
                        key={m}
                        onClick={() => setSocialMode(m as "photos" | "video" | "audio" | "thumbnail")}
                        className={cn(
                          "h-8 rounded-lg border px-3 text-[12.5px] font-medium transition-colors cursor-pointer",
                          socialMode === m
                            ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                            : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-soft)] hover:bg-[var(--surface-3)]"
                        )}
                      >
                        {m === "photos" ? "Fotoğraf" : m === "video" ? "Video" : m === "audio" ? "Ses (MP3)" : "Kapak"}
                      </button>
                    ))}
                    {socialMode === "video" && (webProbe.availableHeights?.length || 0) > 0 && (
                      <select
                        value={socialHeight}
                        onChange={(e) => setSocialHeight(Number(e.target.value))}
                        className="h-8 rounded-lg border border-[var(--border-strong)] bg-[var(--input)] px-2.5 text-[12.5px] text-[var(--text)] cursor-pointer"
                      >
                        {(webProbe.availableHeights || []).map((h) => (
                          <option key={h} value={h}>
                            {h}p
                          </option>
                        ))}
                      </select>
                    )}
                  </div>
                  <button
                    onClick={() =>
                      bridge?.downloadWeb(
                        webProbe.url,
                        socialMode,
                        socialMode === "video" ? socialHeight : 0,
                        JSON.stringify(socialSelectedIds)
                      )
                    }
                    className="flex h-8 items-center gap-1.5 rounded-lg bg-[var(--primary-bg)] px-3.5 text-[12.5px] font-medium text-[var(--primary-fg)] hover:opacity-90 cursor-pointer"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Seçilenleri indir
                  </button>
                </div>

                {webProbe.items && webProbe.items.length > 1 && (
                  <div className="flex flex-wrap gap-1.5 max-h-[88px] overflow-y-auto pt-1">
                    {webProbe.items.map((it) => {
                      const active = socialSelectedIds.includes(it.id);
                      return (
                        <button
                          key={it.id}
                          onClick={() =>
                            setSocialSelectedIds((prev) =>
                              prev.includes(it.id)
                                ? prev.filter((x) => x !== it.id)
                                : [...prev, it.id].sort((a, b) => a - b)
                            )
                          }
                          className={cn(
                            "flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[12px] cursor-pointer",
                            active
                              ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                              : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--muted)]"
                          )}
                        >
                          {active && <Check className="h-3 w-3" />}
                          <span>{it.label || `${it.id}. öğe`}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </>
            )}

            {webProbe.needsCookies && (
              <div className="flex items-center gap-2 text-[12px] text-[var(--muted)]">
                <span>Tarayıcı çerezi dene:</span>
                {(["firefox", "edge", "chrome", "brave"] as const).map((b) => (
                  <button
                    key={b}
                    onClick={() => bridge?.probeWebUrlWithCookies(webProbe.url, b)}
                    className="rounded-md border border-[var(--border-strong)] bg-[var(--surface-2)] px-2 py-0.5 text-[12px] text-[var(--text-soft)] hover:text-[var(--text)] cursor-pointer"
                  >
                    {b}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Inline Hugging Face Model & Dataset File Picker */}
        {(hf.loading || hf.error || hf.repo) && (
          <div className="flex flex-col gap-3 rounded-xl border border-[var(--border-strong)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="text-[13.5px] font-semibold text-[var(--text)] truncate">
                  {hf.loading ? "Hugging Face deposu taranıyor…" : hf.repo ? hf.repo.id : "Hugging Face"}
                </div>
                <div className="text-[12.5px] text-[var(--muted)] truncate">
                  {hf.error || (hf.repo ? `${hf.repo.totalFiles} dosya bulundu · Küçük ayar dosyaları önce indirilir` : "")}
                </div>
              </div>
              <button
                onClick={() => bridge?.clearHfRepo()}
                className="grid h-7 w-7 shrink-0 place-items-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {hf.repo && (
              <>
                <div className="max-h-[160px] overflow-y-auto flex flex-col gap-1 pr-1">
                  {hf.repo.files.map((f) => {
                    const checked = hfSelected.has(f.url);
                    return (
                      <label
                        key={f.url}
                        className="flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 hover:bg-[var(--surface-2)] cursor-pointer"
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => {
                            setHfSelected((prev) => {
                              const next = new Set(prev);
                              if (next.has(f.url)) next.delete(f.url);
                              else next.add(f.url);
                              return next;
                            });
                          }}
                          className="accent-[var(--accent)]"
                        />
                        <span className="flex-1 truncate text-[12.5px] text-[var(--text)]">{f.name}</span>
                        {f.recommended && (
                          <span className="rounded bg-[var(--accent-soft)] px-1.5 py-0.5 text-[11px] text-[var(--accent)]">
                            Önerilen
                          </span>
                        )}
                        <span className="tabular font-mono text-[12px] text-[var(--muted)] w-20 text-right">
                          {fmtBytes(f.size)}
                        </span>
                      </label>
                    );
                  })}
                </div>
                <div className="flex items-center justify-between pt-1 border-t border-[var(--border)]">
                  <span className="text-[12px] text-[var(--muted)] tabular">
                    {hfSelected.size} dosya seçildi
                  </span>
                  <button
                    disabled={hfSelected.size === 0}
                    onClick={() => bridge?.downloadHfFiles(JSON.stringify(Array.from(hfSelected)), hf.repo!.subfolder)}
                    className="flex h-8 items-center gap-1.5 rounded-lg bg-[var(--primary-bg)] px-3.5 text-[12.5px] font-medium text-[var(--primary-fg)] hover:opacity-90 disabled:opacity-40 cursor-pointer"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Muta 32x ile indir
                  </button>
                </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* Filter Strip & Bulk Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-1">
          {(
            [
              { id: "all", label: "Tümü", count: counts.all },
              { id: "active", label: "Aktif", count: counts.active },
              { id: "completed", label: "Tamamlanan", count: counts.completed },
              { id: "paused", label: "Duraklatılan", count: counts.paused },
              { id: "failed", label: "Hatalı", count: counts.failed },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              onClick={() => setFilter(tab.id)}
              className={cn(
                "flex h-7 items-center gap-1.5 rounded-md px-2.5 text-[12.5px] font-medium transition-colors cursor-pointer",
                filter === tab.id
                  ? "bg-[var(--surface-3)] text-[var(--text)]"
                  : "text-[var(--muted)] hover:text-[var(--text)]"
              )}
            >
              <span>{tab.label}</span>
              <span className="tabular font-mono text-[11px] opacity-75">{tab.count}</span>
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[var(--muted)]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Listede ara"
              className="h-8 w-44 rounded-lg border border-[var(--border)] bg-[var(--input)] pl-8 pr-2.5 text-[12.5px] text-[var(--text)] placeholder:text-[var(--muted)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>
          <button
            onClick={() => bridge?.downloadAction("pause_all", "[]")}
            disabled={counts.active === 0}
            className="flex h-8 items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 text-[12px] text-[var(--text-soft)] hover:bg-[var(--surface-2)] disabled:opacity-40 cursor-pointer"
            title="Tümünü duraklat"
          >
            <Pause className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => bridge?.downloadAction("resume_all", "[]")}
            disabled={counts.paused === 0 && counts.failed === 0}
            className="flex h-8 items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 text-[12px] text-[var(--text-soft)] hover:bg-[var(--surface-2)] disabled:opacity-40 cursor-pointer"
            title="Tümünü başlat"
          >
            <Play className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Clean Data Table */}
      <div className="flex-1 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)] flex flex-col">
        <div className="grid grid-cols-[minmax(0,2.2fr)_100px_160px_130px_148px] items-center gap-3 border-b border-[var(--border)] bg-[var(--surface-2)] px-4 h-9 text-[12px] font-medium text-[var(--muted)] shrink-0">
          <span>Dosya</span>
          <span className="text-right">Boyut</span>
          <span>Durum ve ilerleme</span>
          <span className="text-right">Hız / kalan</span>
          <span className="text-right">İşlem</span>
        </div>

        <div className="flex-1 overflow-y-auto divide-y divide-[var(--border)]">
          {filteredDownloads.length === 0 ? (
            <div className="flex h-full min-h-[200px] flex-col items-center justify-center gap-2 text-center px-6">
              <Layers className="h-6 w-6 text-[var(--muted)]" strokeWidth={1.5} />
              <div className="text-[14px] font-medium text-[var(--text-soft)]">
                {engine.downloads.length === 0 ? "Henüz indirme yok" : "Bu filtreyle eşleşen indirme yok"}
              </div>
              <p className="text-[12.5px] text-[var(--muted)] max-w-md">
                Yukarıdaki çubuğa dosya bağlantısı, YouTube/Instagram linki, torrent veya Hugging Face model adı yapıştırabilirsiniz.
              </p>
            </div>
          ) : (
            filteredDownloads.map((item) => {
              const badge = statusBadge(item.status);
              const pct = Math.max(0, Math.min(100, Number(item.percent ?? 0)));
              const isDone = item.status === "completed";
              const isRunning = isActiveStatus(item.status);
              return (
                <div
                  key={item.id}
                  className="grid grid-cols-[minmax(0,2.2fr)_100px_160px_130px_148px] items-center gap-3 px-4 py-3 hover:bg-[var(--surface-2)]/60 transition-colors"
                >
                  <div className="min-w-0">
                    <div className="truncate text-[13.5px] font-medium text-[var(--text)]" title={item.fileName}>
                      {item.fileName}
                    </div>
                    <div className="flex items-center gap-2 text-[12px] text-[var(--muted)] truncate">
                      <span>{kindLabel(item.kind, item.url)}</span>
                      <span className="opacity-40">·</span>
                      <span className="truncate">{item.error || item.url}</span>
                    </div>
                  </div>

                  <div className="text-right tabular font-mono text-[12.5px] text-[var(--text-soft)]">
                    {fmtBytes(item.size || item.downloaded)}
                  </div>

                  <div className="flex flex-col gap-1">
                    <div className="flex items-center justify-between text-[11.5px]">
                      <span className={cn("rounded px-1.5 py-0.5 font-medium", badge.cls)}>
                        {badge.label}
                      </span>
                      <span className="tabular font-mono text-[var(--muted)]">{pct.toFixed(0)}%</span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-3)]">
                      <div
                        className={cn(
                          "h-full rounded-full transition-[width] duration-200",
                          isDone ? "bg-[var(--ok)]" : "bg-[var(--accent)]"
                        )}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>

                  <div className="text-right tabular font-mono text-[12px]">
                    <div className="text-[var(--text-soft)]">{isRunning ? fmtSpeed(item.speed) : "—"}</div>
                    {isRunning && item.etaSeconds ? (
                      <div className="text-[11px] text-[var(--muted)]">{fmtEta(item.etaSeconds)}</div>
                    ) : null}
                  </div>

                  <div className="flex items-center justify-end gap-1">
                    {isDone && item.path ? (
                      <>
                        <button
                          onClick={() => bridge?.sendDownloadToBench(item.path!)}
                          className="flex h-7 items-center gap-1 rounded-md border border-[var(--border-strong)] bg-[var(--surface-2)] px-2 text-[11.5px] font-medium text-[var(--text-soft)] hover:border-[var(--accent)] hover:text-[var(--accent)] cursor-pointer"
                          title="Dosya Tezgâhı'na gönder"
                        >
                          <ArrowRight className="h-3.5 w-3.5" />
                          Tezgâh
                        </button>
                        <button
                          onClick={() => bridge?.verifyFileSha256(item.path!, "")}
                          className="grid h-7 w-7 place-items-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                          title="SHA-256 hesapla"
                        >
                          <ShieldCheck className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => bridge?.revealPath(item.path!)}
                          className="grid h-7 w-7 place-items-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                          title="Klasörde göster"
                        >
                          <FolderOpen className="h-3.5 w-3.5" />
                        </button>
                      </>
                    ) : (
                      <>
                        {isRunning ? (
                          <button
                            onClick={() => bridge?.downloadAction("pause", JSON.stringify([item.id]))}
                            className="grid h-7 w-7 place-items-center rounded-md border border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-soft)] hover:text-[var(--text)] cursor-pointer"
                            title="Duraklat"
                          >
                            <Pause className="h-3.5 w-3.5" />
                          </button>
                        ) : (
                          <button
                            onClick={() => bridge?.downloadAction("resume", JSON.stringify([item.id]))}
                            className="grid h-7 w-7 place-items-center rounded-md border border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-soft)] hover:text-[var(--accent)] cursor-pointer"
                            title="Devam et"
                          >
                            <Play className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </>
                    )}
                    <button
                      onClick={() => bridge?.downloadAction("remove", JSON.stringify([item.id]))}
                      className="grid h-7 w-7 place-items-center rounded-md text-[var(--muted)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)] cursor-pointer"
                      title="Listeden kaldır"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
