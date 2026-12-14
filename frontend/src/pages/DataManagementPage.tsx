import React, { useEffect, useState } from "react";
import { Upload, Download, CheckCircle2, AlertCircle } from "lucide-react";
import { api } from "../api/client";
import type { DatasetDetailResponse, DatasetUploadResponse } from "../api/types";
import { useWorkspace } from "../context/WorkspaceContext";
import { SeverityBadge } from "../components/domain/SeverityBadge";

const CANONICAL_TARGETS = [
  "shift_date",
  "shift_id",
  "stage",
  "stage_order",
  "machines",
  "rated_rate",
  "scheduled_min",
  "downtime_min",
  "units_processed",
  "good_units",
  "defects",
  "std_cycle_sec",
  "actual_cycle_sec",
  "starved_min",
  "blocked_min",
  "queue_end",
];

export const DataManagementPage: React.FC = () => {
  const { scenarios, scenarioKey, sourceMode, analysis, selectScenario, setUploadedDataset } =
    useWorkspace();

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadRes, setUploadRes] = useState<DatasetUploadResponse | null>(null);
  const [detail, setDetail] = useState<DatasetDetailResponse | null>(null);
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [uploadErr, setUploadErr] = useState<string | null>(null);

  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [dateFormat, setDateFormat] = useState("auto");
  const [downtimeUnit, setDowntimeUnit] = useState("minutes");
  const [scheduledUnit, setScheduledUnit] = useState("minutes");
  const [cycleUnit, setCycleUnit] = useState("seconds");

  useEffect(() => {
    if (!analysis?.dataset_id) return;
    api
      .getDataset(analysis.dataset_id)
      .then(setDetail)
      .catch(() => setDetail(null));
  }, [analysis?.dataset_id]);

  const handleFileUpload = async (
    file: File,
    explicitMapping?: Record<string, string>
  ) => {
    if (!file.name.toLowerCase().endsWith(".csv")) {
      setUploadErr("Only .csv files are supported.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setUploadErr("File size exceeds the 10 MB upload limit.");
      return;
    }
    setSelectedFile(file);
    setUploading(true);
    setUploadErr(null);
    try {
      const res = await api.uploadCsv(file, explicitMapping, {
        date_format: dateFormat,
        downtime_unit: downtimeUnit,
        scheduled_unit: scheduledUnit,
        cycle_time_unit: cycleUnit,
      });
      setUploadRes(res);
      if (res.mapping_suggestion && !explicitMapping) {
        setMapping(res.mapping_suggestion.suggested_mapping);
      }
      if (res.ok) {
        setUploadedDataset(res);
      }
    } catch (err) {
      setUploadErr(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const previewRows = detail?.preview_rows ?? [];
  const previewCols = previewRows.length > 0 ? Object.keys(previewRows[0]) : [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Data Management &amp; Quality</h1>
          <p className="text-xs text-slate-500">
            Select a synthetic benchmark scenario or upload a shift-level factory CSV (max 10 MB).
          </p>
        </div>
        <a
          href={api.templateUrl()}
          download
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <Download className="w-3.5 h-3.5" /> Download CSV Template
        </a>
      </div>

      {/* Preloaded Scenarios */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {scenarios.map((sc) => {
          const active = sourceMode === "scenario" && scenarioKey === sc.key;
          return (
            <button
              key={sc.key}
              type="button"
              onClick={() => selectScenario(sc.key)}
              className={`text-left border rounded-md p-3.5 transition-colors ${
                active
                  ? "bg-brand-50/60 border-brand-700 ring-1 ring-brand-700"
                  : "bg-white border-slate-200 hover:border-slate-300"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-900">{sc.title}</span>
                {active && (
                  <span className="text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded bg-brand-700 text-white">
                    Active
                  </span>
                )}
              </div>
              <p className="mt-1 text-xs text-slate-600 line-clamp-2">{sc.description}</p>
              <div className="mt-2 text-[11px] text-slate-500 tabular-nums">
                Demand: {sc.demand_per_hr} u/hr · Expected: {sc.expected_bottleneck}
              </div>
            </button>
          );
        })}
      </div>

      {/* CSV Upload with Drag-and-Drop */}
      <div className="bg-white border border-slate-200 rounded-md p-4 space-y-4">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            const dropped = e.dataTransfer.files?.[0];
            if (dropped) void handleFileUpload(dropped);
          }}
          className={`border-2 border-dashed rounded-md p-4 flex flex-wrap items-center justify-between gap-3 transition-colors ${
            dragActive ? "border-brand-700 bg-brand-50/50" : "border-slate-300 bg-slate-50/50"
          }`}
        >
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Upload Custom Production CSV</h2>
            <p className="text-xs text-slate-500">
              Drag and drop a CSV file here or browse. One row per (stage × shift), max 10 MB.
            </p>
          </div>
          <label className="inline-flex items-center gap-2 px-3.5 py-2 rounded bg-brand-700 hover:bg-brand-800 text-white text-xs font-semibold cursor-pointer focus-within:ring-2 focus-within:ring-brand-700">
            <Upload className="w-3.5 h-3.5" />
            <span>{uploading ? "Validating..." : "Choose CSV File"}</span>
            <input
              type="file"
              aria-label="Upload production CSV file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void handleFileUpload(file);
              }}
            />
          </label>
        </div>

        {/* Unit & Date Options */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-slate-100">
          <label className="text-xs">
            <span className="block text-slate-500 mb-1">Date Format</span>
            <select
              value={dateFormat}
              onChange={(e) => setDateFormat(e.target.value)}
              className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs bg-white"
            >
              <option value="auto">auto</option>
              <option value="YYYY-MM-DD">YYYY-MM-DD</option>
              <option value="DD/MM/YYYY">DD/MM/YYYY</option>
              <option value="MM/DD/YYYY">MM/DD/YYYY</option>
              <option value="timestamp">timestamp</option>
            </select>
          </label>
          <label className="text-xs">
            <span className="block text-slate-500 mb-1">Downtime Unit</span>
            <select
              value={downtimeUnit}
              onChange={(e) => setDowntimeUnit(e.target.value)}
              className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs bg-white"
            >
              <option value="minutes">minutes</option>
              <option value="hours">hours</option>
            </select>
          </label>
          <label className="text-xs">
            <span className="block text-slate-500 mb-1">Scheduled Unit</span>
            <select
              value={scheduledUnit}
              onChange={(e) => setScheduledUnit(e.target.value)}
              className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs bg-white"
            >
              <option value="minutes">minutes</option>
              <option value="hours">hours</option>
            </select>
          </label>
          <label className="text-xs">
            <span className="block text-slate-500 mb-1">Cycle Time Unit</span>
            <select
              value={cycleUnit}
              onChange={(e) => setCycleUnit(e.target.value)}
              className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs bg-white"
            >
              <option value="seconds">seconds</option>
              <option value="minutes">minutes</option>
            </select>
          </label>
        </div>

        {uploadErr && (
          <div className="bg-rose-50 border border-rose-200 text-rose-800 rounded p-3 text-xs flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{uploadErr}</span>
          </div>
        )}

        {uploadRes && !uploadRes.ok && (
          <div className="bg-rose-50 border border-rose-200 rounded p-3 space-y-2">
            <div className="text-xs font-semibold text-rose-800">
              Validation failed for {uploadRes.filename}:
            </div>
            <ul className="list-disc pl-5 text-xs text-rose-700 space-y-0.5">
              {uploadRes.errors.map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          </div>
        )}

        {uploadRes && uploadRes.columns.length > 0 && (
          <div className="border-t border-slate-200 pt-3 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">
                Column Mapping ({uploadRes.columns.length} source columns)
              </span>
              {selectedFile && (
                <button
                  type="button"
                  onClick={() => void handleFileUpload(selectedFile, mapping)}
                  className="px-3 py-1 rounded bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
                >
                  Apply Mapping &amp; Re-validate
                </button>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {uploadRes.columns.map((col) => (
                <label key={col} className="flex items-center justify-between gap-2 text-xs bg-slate-50 border border-slate-200 rounded px-2.5 py-1.5">
                  <span className="font-medium text-slate-700 truncate">{col}</span>
                  <select
                    value={mapping[col] ?? "(Ignore)"}
                    onChange={(e) => {
                      const val = e.target.value;
                      setMapping((prev) => {
                        const next = { ...prev };
                        if (val === "(Ignore)") delete next[col];
                        else next[col] = val;
                        return next;
                      });
                    }}
                    className="border border-slate-300 rounded px-1.5 py-1 text-xs bg-white"
                  >
                    <option value="(Ignore)">(Ignore)</option>
                    {CANONICAL_TARGETS.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
          </div>
        )}

        {uploadRes?.ok && (
          <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 rounded p-3 text-xs flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>
              Imported <strong>{uploadRes.row_count}</strong> rows from{" "}
              <strong>{uploadRes.filename}</strong>.
            </span>
          </div>
        )}
      </div>

      {/* Data Quality Report */}
      {detail && (
        <div className="bg-white border border-slate-200 rounded-md p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Data Quality Report</h2>
            <SeverityBadge tier={detail.quality_report.quality_grade} />
          </div>
          <p className="text-xs text-slate-600">{detail.quality_report.summary}</p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs pt-1">
            <div>
              <span className="text-slate-500 block">Completeness</span>
              <span className="font-semibold text-slate-900 tabular-nums">
                {detail.quality_report.completeness_pct.toFixed(1)}%
              </span>
            </div>
            <div>
              <span className="text-slate-500 block">Total Rows</span>
              <span className="font-semibold text-slate-900 tabular-nums">
                {detail.quality_report.total_rows}
              </span>
            </div>
            <div>
              <span className="text-slate-500 block">Available Signals</span>
              <span className="font-medium text-slate-800">
                {detail.quality_report.available_signals.join(", ")}
              </span>
            </div>
            <div>
              <span className="text-slate-500 block">Missing Signals</span>
              <span className="font-medium text-slate-800">
                {detail.quality_report.missing_signals.length > 0
                  ? detail.quality_report.missing_signals.join(", ")
                  : "None"}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Data Preview Table */}
      {previewRows.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Canonical Dataset Preview</h2>
            <span className="text-xs text-slate-500 tabular-nums">
              Showing {previewRows.length} of {detail?.row_count ?? previewRows.length} rows
            </span>
          </div>
          <div className="overflow-x-auto max-h-96">
            <table className="min-w-full text-xs text-left">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
                <tr>
                  {previewCols.map((col) => (
                    <th key={col} className="px-3 py-2 font-semibold whitespace-nowrap">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {previewRows.slice(0, 50).map((row, rIdx) => (
                  <tr key={rIdx} className="hover:bg-slate-50">
                    {previewCols.map((col) => (
                      <td key={col} className="px-3 py-1.5 whitespace-nowrap tabular-nums text-slate-700">
                        {row[col] === null || row[col] === undefined ? "—" : String(row[col])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
