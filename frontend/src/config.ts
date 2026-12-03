// Working product name; change it here and in index.html <title>.
export const APP_NAME = "Tidyscope";

export const SUPPORTED_EXTENSIONS = [".csv", ".tsv", ".txt", ".xlsx", ".xlsm"];
/** Used only until the server reports its real limit (GET /api/limits); the smallest deployed limit. */
export const DEFAULT_MAX_UPLOAD_MB = 25;

// Must match backend/engine/pipeline.py STAGES.
export const STAGES: { key: string; label: string }[] = [
  { key: "reading", label: "Reading the file" },
  { key: "schema", label: "Understanding each column" },
  { key: "planning", label: "Planning the cleaning steps" },
  { key: "cleaning", label: "Cleaning the data" },
  { key: "profiling", label: "Profiling the cleaned data" },
  { key: "eda", label: "Finding relationships and insights" },
];
