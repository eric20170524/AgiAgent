import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  X,
  Scale,
  Play,
  Loader2,
  ChevronDown,
  ChevronRight,
  Trophy,
  AlertTriangle,
  Paperclip,
  FileText,
  Trash2,
  Radio,
  CheckCircle2,
  XCircle,
} from 'lucide-react';

interface CatalogModel {
  id: string;
  name: string;
  vendor?: string;
  tags?: string[];
  role_hint?: string;
}

interface DesignerDraft {
  id: string;
  style: string;
  model: string;
}

interface AttachmentDraft {
  name: string;
  content: string;
  media_type: string;
  size: number;
  truncated?: boolean;
}

interface ProbeResult {
  id: string;
  ok: boolean;
  latency_ms?: number;
  error?: string;
  sample?: string;
}

interface DesignJudgePanelProps {
  open: boolean;
  onClose: () => void;
  lang?: 'zh' | 'en';
}

const MAX_FILE_CHARS = 80_000;
const MAX_FILES = 12;

const t = {
  zh: {
    title: '方案评审 · Design Judge',
    subtitle: '并行提案 → 统一评判（OpenRouter）',
    requirement: '需求描述',
    requirementPh: '描述你要评审的设计 / 架构 / 产品需求…',
    attach: '添加文件',
    attachments: '附件',
    designers: '提案设计师',
    style: '风格',
    model: '模型',
    judge: '评判模型',
    run: '开始并行评审',
    running: '并行生成与评判中…',
    best: '最优方案',
    scores: '评分明细',
    proposals: '全部提案',
    summary: '评判总结',
    duration: '耗时',
    notReady: 'OpenRouter 未就绪',
    close: '关闭',
    empty: '填写需求或添加文件后运行评审',
    total: '总分',
    error: '错误',
    probe: '测试推荐模型',
    probing: '探测中…',
    probeOk: '可调用',
    probeFail: '不可用',
    probeSummary: '探测结果',
    truncated: '已截断',
    binarySkip: '已跳过二进制文件',
  },
  en: {
    title: 'Design Judge',
    subtitle: 'Parallel proposals → LLM-as-Judge (OpenRouter)',
    requirement: 'Requirement',
    requirementPh: 'Describe the design / architecture / product need…',
    attach: 'Add files',
    attachments: 'Attachments',
    designers: 'Designers',
    style: 'Style',
    model: 'Model',
    judge: 'Judge model',
    run: 'Run parallel review',
    running: 'Generating & judging…',
    best: 'Best proposal',
    scores: 'Scores',
    proposals: 'All proposals',
    summary: 'Judge summary',
    duration: 'Duration',
    notReady: 'OpenRouter not ready',
    close: 'Close',
    empty: 'Enter a requirement or attach files, then run',
    total: 'Total',
    error: 'Error',
    probe: 'Probe models',
    probing: 'Probing…',
    probeOk: 'OK',
    probeFail: 'Failed',
    probeSummary: 'Probe results',
    truncated: 'truncated',
    binarySkip: 'Skipped binary file',
  },
};

function isLikelyText(file: File): boolean {
  if (file.type.startsWith('text/')) return true;
  if (
    /json|xml|javascript|typescript|markdown|yaml|x-yaml|csv|html|svg|python|shell|sql/.test(
      file.type
    )
  ) {
    return true;
  }
  const name = file.name.toLowerCase();
  return /\.(txt|md|markdown|json|ya?ml|csv|tsv|xml|html?|css|scss|less|js|jsx|ts|tsx|py|rs|go|java|kt|c|cc|cpp|h|hpp|rb|php|sh|bash|zsh|sql|toml|ini|cfg|conf|env|log|diff|patch|svg|vue|svelte|r|m|mm|swift|dart|lua|pl|pm|gradle|dockerfile|makefile)$/i.test(
    name
  ) || /(^|\/)(dockerfile|makefile|gemfile|rakefile|procfile)$/i.test(name);
}

export const DesignJudgePanel: React.FC<DesignJudgePanelProps> = ({
  open,
  onClose,
  lang = 'zh',
}) => {
  const labels = t[lang];
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [models, setModels] = useState<CatalogModel[]>([]);
  const [designers, setDesigners] = useState<DesignerDraft[]>([
    { id: 'designer_a', style: lang === 'zh' ? '极简实用' : 'Minimal practical', model: 'deepseek/deepseek-v4-flash-0731' },
    { id: 'designer_b', style: lang === 'zh' ? '创新大胆' : 'Bold innovative', model: 'x-ai/grok-4.5' },
    { id: 'designer_c', style: lang === 'zh' ? '稳重可靠' : 'Reliable solid', model: 'deepseek/deepseek-v4-pro' },
  ]);
  const [judgeModel, setJudgeModel] = useState('x-ai/grok-4.5');
  const [requirement, setRequirement] = useState('');
  const [attachments, setAttachments] = useState<AttachmentDraft[]>([]);
  const [running, setRunning] = useState(false);
  const [probing, setProbing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [orReady, setOrReady] = useState<boolean | null>(null);
  const [result, setResult] = useState<any | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [probeResults, setProbeResults] = useState<ProbeResult[] | null>(null);

  const probeMap = useMemo(() => {
    const m = new Map<string, ProbeResult>();
    (probeResults || []).forEach((r) => m.set(r.id, r));
    return m;
  }, [probeResults]);

  const modelOptions = useMemo(() => {
    const ids = new Set(models.map((m) => m.id));
    for (const d of designers) ids.add(d.model);
    ids.add(judgeModel);
    const fromCatalog = models.map((m) => {
      const probe = probeMap.get(m.id);
      const badge =
        probe == null ? '' : probe.ok ? ` ✓` : ` ✗`;
      return { id: m.id, label: `${m.name}${badge} (${m.id})` };
    });
    const extras = [...ids]
      .filter((id) => !models.some((m) => m.id === id))
      .map((id) => {
        const probe = probeMap.get(id);
        const badge = probe == null ? '' : probe.ok ? ' ✓' : ' ✗';
        return { id, label: `${id}${badge}` };
      });
    return [...fromCatalog, ...extras];
  }, [models, designers, judgeModel, probeMap]);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch('/api/design-judge/models');
        if (!res.ok) throw new Error(await res.text());
        const data = await res.json();
        if (cancelled) return;
        setModels(data.models || []);
        setOrReady(Boolean(data.openrouter?.configured));
        if (data.defaults?.judge_model) setJudgeModel(data.defaults.judge_model);
        if (Array.isArray(data.defaults?.designers) && data.defaults.designers.length) {
          setDesigners(
            data.defaults.designers.map((d: any) => ({
              id: String(d.id),
              style: String(d.style || ''),
              model: String(d.model || ''),
            }))
          );
        }
      } catch (e: any) {
        if (!cancelled) {
          setError(e?.message || String(e));
          setOrReady(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [open]);

  const updateDesigner = useCallback((idx: number, patch: Partial<DesignerDraft>) => {
    setDesigners((prev) => prev.map((d, i) => (i === idx ? { ...d, ...patch } : d)));
  }, []);

  const handleFiles = useCallback(
    async (fileList: FileList | null) => {
      if (!fileList || fileList.length === 0) return;
      const next: AttachmentDraft[] = [];
      const errors: string[] = [];
      for (const file of Array.from(fileList)) {
        if (attachments.length + next.length >= MAX_FILES) {
          errors.push(`max ${MAX_FILES} files`);
          break;
        }
        if (!isLikelyText(file)) {
          errors.push(`${labels.binarySkip}: ${file.name}`);
          continue;
        }
        try {
          let text = await file.text();
          let truncated = false;
          if (text.length > MAX_FILE_CHARS) {
            text = text.slice(0, MAX_FILE_CHARS);
            truncated = true;
          }
          next.push({
            name: file.name,
            content: text,
            media_type: file.type || 'text/plain',
            size: file.size,
            truncated,
          });
        } catch (e: any) {
          errors.push(`${file.name}: ${e?.message || e}`);
        }
      }
      if (next.length) {
        setAttachments((prev) => [...prev, ...next]);
      }
      if (errors.length) {
        setError(errors.join('; '));
      }
      if (fileInputRef.current) fileInputRef.current.value = '';
    },
    [attachments.length, labels.binarySkip]
  );

  const removeAttachment = useCallback((idx: number) => {
    setAttachments((prev) => prev.filter((_, i) => i !== idx));
  }, []);

  const handleProbe = useCallback(async () => {
    if (probing || orReady === false) return;
    setProbing(true);
    setError(null);
    try {
      const res = await fetch('/api/design-judge/probe-models', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ concurrency: 3 }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || data.message || `HTTP ${res.status}`);
      }
      setProbeResults(data.results || []);
    } catch (e: any) {
      setError(e?.message || String(e));
    } finally {
      setProbing(false);
    }
  }, [probing, orReady]);

  const canRun = Boolean(requirement.trim() || attachments.length) && orReady !== false;

  const handleRun = useCallback(async () => {
    if (!canRun || running) return;
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const res = await fetch('/api/design-judge/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          requirement: requirement.trim(),
          designers,
          judge_model: judgeModel,
          temperature: 0.4,
          attachments: attachments.map((a) => ({
            name: a.name,
            content: a.content,
            media_type: a.media_type,
            size: a.size,
            truncated: a.truncated,
          })),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || data.message || `HTTP ${res.status}`);
      }
      setResult(data);
      if (data.best_proposal?.id) {
        setExpanded({ [data.best_proposal.id]: true });
      }
    } catch (e: any) {
      setError(e?.message || String(e));
    } finally {
      setRunning(false);
    }
  }, [canRun, running, requirement, designers, judgeModel, attachments]);

  if (!open) return null;

  const probeOk = probeResults?.filter((r) => r.ok).length ?? 0;
  const probeTotal = probeResults?.length ?? 0;

  return (
    <div className="fixed inset-0 z-50 flex justify-end theme-overlay backdrop-blur-sm">
      <div className="absolute inset-0" onClick={onClose} aria-hidden />
      <div className="relative h-full w-full max-w-xl theme-drawer border-l border-cyber-border shadow-2xl flex flex-col animate-fade-in">
        {/* Header */}
        <div className="px-5 py-4 border-b border-cyber-border flex items-start justify-between gap-3 shrink-0">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <div className="p-1.5 rounded-lg border border-violet-500/30 bg-violet-500/10">
                <Scale className="w-4 h-4 text-violet-400" />
              </div>
              <div>
                <h2 className="text-sm font-extrabold text-cyber-text tracking-wide">{labels.title}</h2>
                <p className="text-[10px] text-slate-500 font-mono">{labels.subtitle}</p>
              </div>
            </div>
            {orReady === false && (
              <div className="mt-2 flex items-center gap-1.5 text-[10px] text-amber-400 font-mono">
                <AlertTriangle className="w-3 h-3" />
                {labels.notReady}
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-md text-slate-400 hover:text-cyber-text hover:bg-slate-900 border border-transparent hover:border-slate-800"
            title={labels.close}
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Form */}
        <div className="flex-1 min-h-0 overflow-y-auto px-5 py-4 space-y-4">
          <div>
            <div className="flex items-center justify-between gap-2 mb-1.5">
              <label className="block text-[10px] font-bold uppercase tracking-widest text-slate-500 font-mono">
                {labels.requirement}
              </label>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleProbe}
                  disabled={probing || orReady === false}
                  className="flex items-center gap-1 px-2 py-1 rounded border border-cyan-500/30 bg-cyan-950/20 text-[10px] font-mono text-cyan-300 hover:border-cyan-400/50 disabled:opacity-50"
                >
                  {probing ? (
                    <Loader2 className="w-3 h-3 animate-spin" />
                  ) : (
                    <Radio className="w-3 h-3" />
                  )}
                  {probing ? labels.probing : labels.probe}
                </button>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={running || attachments.length >= MAX_FILES}
                  className="flex items-center gap-1 px-2 py-1 rounded border border-slate-700 bg-slate-900/60 text-[10px] font-mono text-slate-300 hover:border-slate-500 disabled:opacity-50"
                >
                  <Paperclip className="w-3 h-3" />
                  {labels.attach}
                </button>
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  className="hidden"
                  onChange={(e) => handleFiles(e.target.files)}
                />
              </div>
            </div>
            <textarea
              value={requirement}
              onChange={(e) => setRequirement(e.target.value)}
              rows={4}
              placeholder={labels.requirementPh}
              disabled={running}
              className="w-full bg-slate-950 border border-cyber-border focus:border-violet-500 rounded-lg p-3 text-xs text-cyber-text placeholder-slate-600 focus:outline-none focus:ring-1 focus:ring-violet-500 resize-none"
            />
          </div>

          {attachments.length > 0 && (
            <div>
              <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 font-mono mb-1.5">
                {labels.attachments} ({attachments.length})
              </div>
              <div className="space-y-1">
                {attachments.map((a, idx) => (
                  <div
                    key={`${a.name}-${idx}`}
                    className="flex items-center justify-between gap-2 rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5 text-[11px]"
                  >
                    <div className="flex items-center gap-1.5 min-w-0">
                      <FileText className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                      <span className="truncate font-mono text-slate-300" title={a.name}>
                        {a.name}
                      </span>
                      <span className="text-[9px] text-slate-600 shrink-0">
                        {(a.size / 1024).toFixed(1)} KB
                        {a.truncated ? ` · ${labels.truncated}` : ''}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => removeAttachment(idx)}
                      className="p-1 text-slate-500 hover:text-rose-400"
                      disabled={running}
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {probeResults && (
            <div className="rounded-lg border border-slate-800 bg-slate-950/40 p-2.5">
              <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 font-mono mb-2">
                {labels.probeSummary}: {probeOk}/{probeTotal} {labels.probeOk}
              </div>
              <div className="max-h-36 overflow-y-auto space-y-1">
                {probeResults.map((r) => (
                  <div
                    key={r.id}
                    className="flex items-start justify-between gap-2 text-[10px] font-mono"
                  >
                    <span className="flex items-center gap-1 min-w-0">
                      {r.ok ? (
                        <CheckCircle2 className="w-3 h-3 text-emerald-400 shrink-0" />
                      ) : (
                        <XCircle className="w-3 h-3 text-rose-400 shrink-0" />
                      )}
                      <span className="truncate text-slate-300" title={r.id}>
                        {r.id}
                      </span>
                    </span>
                    <span
                      className={`shrink-0 ${r.ok ? 'text-emerald-400' : 'text-rose-400'}`}
                      title={r.error || r.sample}
                    >
                      {r.ok ? `${r.latency_ms}ms` : labels.probeFail}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 font-mono mb-2">
              {labels.designers}
            </div>
            <div className="space-y-2">
              {designers.map((d, idx) => (
                <div
                  key={d.id}
                  className="rounded-lg border border-slate-800 bg-slate-950/50 p-2.5 grid grid-cols-1 gap-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-mono font-bold text-cyan-400">{d.id}</span>
                    {probeMap.get(d.model) && (
                      <span
                        className={`text-[9px] font-mono ${
                          probeMap.get(d.model)!.ok ? 'text-emerald-400' : 'text-rose-400'
                        }`}
                      >
                        {probeMap.get(d.model)!.ok ? labels.probeOk : labels.probeFail}
                      </span>
                    )}
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="text-[9px] text-slate-500 font-mono">{labels.style}</label>
                      <input
                        value={d.style}
                        onChange={(e) => updateDesigner(idx, { style: e.target.value })}
                        disabled={running}
                        className="w-full mt-0.5 bg-slate-900 border border-slate-800 rounded px-2 py-1.5 text-[11px] text-cyber-text focus:outline-none focus:border-violet-500"
                      />
                    </div>
                    <div>
                      <label className="text-[9px] text-slate-500 font-mono">{labels.model}</label>
                      <select
                        value={d.model}
                        onChange={(e) => updateDesigner(idx, { model: e.target.value })}
                        disabled={running}
                        className="w-full mt-0.5 bg-slate-900 border border-slate-800 rounded px-2 py-1.5 text-[11px] text-cyber-text focus:outline-none focus:border-violet-500"
                      >
                        {modelOptions.map((m) => (
                          <option key={`${d.id}-${m.id}`} value={m.id}>
                            {m.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-[10px] font-bold uppercase tracking-widest text-slate-500 font-mono mb-1.5">
              {labels.judge}
            </label>
            <select
              value={judgeModel}
              onChange={(e) => setJudgeModel(e.target.value)}
              disabled={running}
              className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-2 text-[11px] text-cyber-text focus:outline-none focus:border-violet-500"
            >
              {modelOptions.map((m) => (
                <option key={`judge-${m.id}`} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            onClick={handleRun}
            disabled={running || !canRun}
            className="w-full flex items-center justify-center gap-2 py-2.5 rounded-lg bg-violet-600 hover:bg-violet-500 disabled:bg-slate-800 disabled:text-slate-600 text-white text-xs font-semibold transition shadow-[0_0_15px_rgba(139,92,246,0.2)]"
          >
            {running ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                {labels.running}
              </>
            ) : (
              <>
                <Play className="w-3.5 h-3.5 fill-current" />
                {labels.run}
              </>
            )}
          </button>

          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-950/20 px-3 py-2 text-[11px] text-rose-300 font-mono break-all">
              {labels.error}: {error}
            </div>
          )}

          {result && (
            <div className="space-y-3 pt-2 border-t border-cyber-border">
              <div className="flex items-center justify-between text-[10px] font-mono text-slate-500">
                <span>
                  {labels.duration}: {result.duration_ms ?? '—'} ms
                  {Array.isArray(result.attachments) && result.attachments.length > 0
                    ? ` · ${result.attachments.length} files`
                    : ''}
                </span>
                {result.error && <span className="text-amber-400">{result.error}</span>}
              </div>

              {result.final_report && (
                <div className="rounded-lg border border-violet-500/25 bg-violet-950/10 p-3">
                  <div className="text-[10px] font-bold uppercase tracking-widest text-violet-400 mb-1.5 flex items-center gap-1">
                    <Trophy className="w-3 h-3" /> {labels.summary}
                  </div>
                  <p className="text-xs text-slate-300 leading-relaxed whitespace-pre-wrap">
                    {result.final_report}
                  </p>
                </div>
              )}

              {result.best_proposal?.content && (
                <div className="rounded-lg border border-emerald-500/25 bg-emerald-950/10 p-3">
                  <div className="text-[10px] font-bold uppercase tracking-widest text-emerald-400 mb-1">
                    {labels.best}: {result.best_proposal.id}
                    <span className="text-slate-500 font-normal ml-2">
                      {result.best_proposal.style} · {result.best_proposal.model}
                    </span>
                  </div>
                  <pre className="text-[11px] text-slate-300 whitespace-pre-wrap font-sans leading-relaxed max-h-48 overflow-y-auto">
                    {result.best_proposal.content}
                  </pre>
                </div>
              )}

              {Array.isArray(result.scores) && result.scores.length > 0 && (
                <div>
                  <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 font-mono mb-1.5">
                    {labels.scores}
                  </div>
                  <div className="space-y-1.5">
                    {result.scores.map((s: any) => (
                      <div
                        key={s.id}
                        className="rounded border border-slate-800 bg-slate-950 px-2.5 py-2 text-[11px] font-mono"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-cyan-300">{s.id}</span>
                          <span className="text-emerald-400 font-bold">
                            {labels.total}: {s.total}
                          </span>
                        </div>
                        {s.details && (
                          <div className="mt-1 grid grid-cols-2 gap-x-2 gap-y-0.5 text-[9px] text-slate-500">
                            {Object.entries(s.details).map(([k, v]) => (
                              <span key={k}>
                                {k}: <span className="text-slate-300">{String(v)}</span>
                              </span>
                            ))}
                          </div>
                        )}
                        {s.reason && (
                          <p className="mt-1 text-[10px] text-slate-400 font-sans">{s.reason}</p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {Array.isArray(result.proposals) && result.proposals.length > 0 && (
                <div>
                  <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 font-mono mb-1.5">
                    {labels.proposals}
                  </div>
                  <div className="space-y-1">
                    {result.proposals.map((p: any) => {
                      const isOpen = expanded[p.id];
                      return (
                        <div key={p.id} className="rounded border border-slate-800 bg-slate-950/60">
                          <button
                            type="button"
                            onClick={() =>
                              setExpanded((prev) => ({ ...prev, [p.id]: !prev[p.id] }))
                            }
                            className="w-full flex items-center justify-between px-2.5 py-2 text-left text-[11px]"
                          >
                            <span className="flex items-center gap-1.5 min-w-0">
                              {isOpen ? (
                                <ChevronDown className="w-3 h-3 text-slate-500 shrink-0" />
                              ) : (
                                <ChevronRight className="w-3 h-3 text-slate-500 shrink-0" />
                              )}
                              <span className="font-mono font-bold text-slate-300 truncate">
                                {p.id}
                              </span>
                              <span className="text-[9px] text-slate-500 truncate">
                                {p.style} · {p.model}
                              </span>
                            </span>
                            {p.error && (
                              <span className="text-[9px] text-rose-400 shrink-0">{labels.error}</span>
                            )}
                          </button>
                          {isOpen && (
                            <pre className="px-3 pb-3 text-[11px] text-slate-400 whitespace-pre-wrap font-sans leading-relaxed max-h-40 overflow-y-auto border-t border-slate-900">
                              {p.content}
                            </pre>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {!result && !error && !running && (
            <p className="text-center text-[11px] text-slate-600 font-mono italic py-4">
              {labels.empty}
            </p>
          )}
        </div>
      </div>
    </div>
  );
};
