export interface FileItemDTO {
  path: string;
  name: string;
  ext: string;
  folder: string;
  sizeText: string;
  category: string;
  previewDataUrl?: string;
  pageCount?: number;
}

export interface LastResultDTO {
  id: string;
  operation: string;
  fileName: string;
  beforeBytes: number;
  afterBytes: number;
  outputPath: string;
}

export interface ToolDTO {
  id: string;
  label: string;
}

export interface LibraryEntryDTO {
  timestamp: string;
  operation: string;
  inputs: string[];
  outputs: string[];
}

export interface ToolchainDTO {
  name: string;
  available: boolean;
  path: string;
}

export interface AppSettingsDTO {
  language: "tr" | "en";
  theme: string;
  resolved_theme: string;
  seasonal_effects?: boolean;
  global_wheel_enabled: boolean;
  wheel_hold_to_keep?: boolean;
  wheel_toggle_hotkey?: string;
  trim_in_hotkey?: string;
  trim_out_hotkey?: string;
  batch_download_subfolder?: boolean;
  context_menu_enabled: boolean;
  chord_tools: string;
  chord_convert: string;
  chord_actions: string;
  wheel_style: string;
  wheel_scale: number;
  sound_feedback: boolean;
  sound_volume: number;
  photo_studio_window_size?: "compact" | "large" | "fullscreen";
  video_studio_window_size?: "compact" | "large" | "fullscreen";
  show_live_preview?: boolean;
  show_result_toast?: boolean;
  keep_in_tray: boolean;
  launch_at_login: boolean;
  auto_check_updates?: boolean;
  pause_on_fullscreen: boolean;
  excluded_apps: string[];
  output_mode: "alongside" | "custom" | "ask";
  custom_output_dir: string;
  web_download_dir: string;
  web_cookies_browser: "none" | "chrome" | "edge" | "brave" | "firefox";
  image_quality: number;
  webp_quality: number;
  video_crf: number;
  audio_bitrate: string;
  keep_metadata: boolean;
  // Muta v2.0 — Embedded 32x engine + unified settings
  download_connections: number;
  speed_limit_mbps: number;
  game_mode_enabled: boolean;
  game_mode_limit_mbps: number;
  auto_categorize_downloads: boolean;
  auto_extract_zip: boolean;
  post_download_action: "none" | "sleep" | "shutdown";
  hf_token: string;
}

export interface WebQualityOptionDTO {
  height: number;
  label: string;
  sizeMb?: number | null;
  codec?: string;
}

export interface WebMediaItemDTO {
  id: number;
  kind: "photo" | "video";
  label: string;
  width?: number;
  height?: number;
  ext?: string;
  thumbUrl?: string;
  thumbDataUrl?: string;
  durationSec?: number;
}

export interface WebProbeDTO {
  loading: boolean;
  text: string;
  url: string;
  platform?: string;
  platformLabel?: string;
  title?: string;
  uploader?: string;
  durationSec?: number;
  thumbnailUrl?: string;
  suggestedMode?: "photos" | "video" | "audio" | "thumbnail";
  availableModes?: ("photos" | "video" | "audio" | "thumbnail")[];
  availableHeights?: number[];
  qualityOptions?: WebQualityOptionDTO[];
  photoCount?: number;
  hasVideo?: boolean;
  items?: WebMediaItemDTO[];
  errorCode?: string;
  errorTitle?: string;
  errorMessage?: string;
  needsCookies?: boolean;
  rawError?: string;
  attempted?: string[];
  probeSeq?: number;
}

export interface EngineDownloadDTO {
  id: string;
  fileName: string;
  url: string;
  kind: string;
  status: string;
  percent?: number | null;
  downloaded: number;
  size?: number | null;
  speed?: number | null;
  etaSeconds?: number | null;
  detail?: string | null;
  folder?: string;
  path?: string;
  category?: string;
  queue?: string | null;
  error?: string | null;
  addedAt?: number;
  finishedAt?: number | null;
  inTrash?: boolean;
}

export interface EngineStateDTO {
  available: boolean;
  starting: boolean;
  ready: boolean;
  error: string;
  downloads: EngineDownloadDTO[];
  totalSpeedBps: number;
  activeCount: number;
  activeGame: string | null;
  effectiveLimitBps: number;
}

export interface HfFileDTO {
  name: string;
  size: number;
  sha256: string;
  url: string;
  recommended: boolean;
  selected: boolean;
}

export interface HfRepoDTO {
  id: string;
  owner: string;
  repo: string;
  kind: "model" | "dataset";
  revision: string;
  subfolder: string;
  totalFiles: number;
  files: HfFileDTO[];
}

export interface HfStateDTO {
  loading: boolean;
  error: string;
  repo: HfRepoDTO | null;
}

export interface BrowserBridgeDTO {
  available: boolean;
  chromiumExtDir: string;
  firefoxExtDir: string;
  browsers: Record<string, unknown>;
  error?: string;
}

export interface ShaResultDTO {
  path: string;
  sha256: string;
  expected: string;
  matched: boolean | null;
}

export interface WebDownloadStateDTO {
  active: boolean;
  label: string;
}

export interface ActiveJobDTO {
  id: string;
  label: string;
  percent: number;
  status: "running" | "done" | "error";
}

export interface UpdateStateDTO {
  status: "idle" | "checking" | "upToDate" | "available" | "downloading" | "installing" | "error";
  currentVersion: string;
  latestVersion: string;
  releaseNotes: string;
  downloadUrl: string;
  assetName: string;
  assetSize: number;
  releasePageUrl: string;
  progress: number;
  downloadedBytes: number;
  totalBytes: number;
  error: string;
  dismissed: boolean;
}

export interface AppStateSnapshot {
  version: string;
  files: FileItemDTO[];
  convertTargets: string[];
  availableTools: ToolDTO[];
  fileActions: ToolDTO[];
  conversionMatrix: Record<string, string[]>;
  library: LibraryEntryDTO[];
  toolchain: ToolchainDTO[];
  settings: AppSettingsDTO;
  busy: boolean;
  activeJobs?: ActiveJobDTO[];
  statusText: string;
  activeTab: "downloads" | "bench" | "library" | "settings" | string;
  webProbe: WebProbeDTO;
  webDownload?: WebDownloadStateDTO;
  engine: EngineStateDTO;
  hf: HfStateDTO;
  browserBridge: BrowserBridgeDTO;
  shaResult: ShaResultDTO | null;
  lastResult?: LastResultDTO | null;
  update?: UpdateStateDTO;
}

export interface QtBridge {
  getState: (cb?: (raw: string) => void) => void;
  setTab: (tabId: string) => void;
  chooseFiles: () => void;
  pasteClipboard: () => void;
  removeFile: (path: string) => void;
  clearFiles: () => void;
  runConvert: (fmt: string, pathsJson: string) => void;
  runBatchConvert: (itemsJson: string) => void;
  runRecipe: (recipeId: string, pathsJson: string) => void;
  runTool: (toolId: string, pathsJson: string) => void;
  runFileAction: (actionId: string, pathsJson: string) => void;
  openWheel: (mode: string) => void;
  openFloatShelf: () => void;
  openSettings: () => void;
  startWindowDrag: () => void;
  minimizeWindow: () => void;
  closeWindow: () => void;
  revealPath: (path: string) => void;
  copyPathText: (path: string) => void;
  getPdfPagePreview?: (path: string, pageIndex: number, cb: (dataUrl: string) => void) => void;
  startFileDrag?: (path: string, targetFormat: string) => void;
  sendDownloadToBench: (path: string) => void;
  clearLibrary: () => void;
  // Unified Engine / HF / Social
  submitSmartUrl: (url: string) => void;
  addDownloadBatch: (urlsJson: string) => void;
  downloadHfFiles: (urlsJson: string, subfolder: string) => void;
  clearHfRepo: () => void;
  clearWebProbe: () => void;
  downloadAction: (action: string, idsJson: string) => void;
  setSpeedLimitMbps: (mbps: number) => void;
  toggleGameMode: (enabled: boolean) => void;
  verifyFileSha256: (path: string, expected: string) => void;
  clearShaResult: () => void;
  repairBrowserBridge: () => void;
  openExtensionFolder: (browser: string) => void;
  // Social media probe & download
  probeWebUrl: (url: string) => void;
  probeWebUrlWithCookies: (url: string, cookiesBrowser: string) => void;
  copyText: (text: string) => void;
  downloadWeb: (url: string, mode: string, maxHeight: number, selectedItemsJson?: string) => void;
  pasteWebLink: (cb?: (text: string) => void) => void;
  chooseWebDir: () => void;
  chooseCustomOutDir: () => void;
  saveSettings: (rawJson: string) => void;
  testSound: () => void;
  rescanTools: () => void;
  checkForUpdates?: () => void;
  installUpdate?: () => void;
  dismissUpdate?: () => void;
  openReleasePage?: () => void;
  stateChanged: {
    connect: (cb: (raw: string) => void) => void;
  };
}

declare global {
  interface Window {
    qt?: { webChannelTransport: unknown };
    QWebChannel?: new (
      transport: unknown,
      cb: (channel: { objects: { bridge: QtBridge } }) => void
    ) => void;
  }
}
