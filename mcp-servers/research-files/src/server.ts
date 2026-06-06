#!/usr/bin/env node
// 本地资料检索 MCP server（只读）。
// 在 data/raw/ 下按公司代码/关键词检索原文，并安全读取文本文件内容。
// 越界保护：所有路径都限制在 data/raw/ 内。
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { promises as fs } from "node:fs";
import * as path from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const PROJECT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
const RAW_DIR = path.join(PROJECT_ROOT, "data", "raw");
const DATA_DIR = path.join(PROJECT_ROOT, "data");
const TEXT_EXT = new Set([".txt", ".md", ".json", ".csv"]);

// 解析 CSV/TSV：处理引号包裹与转义引号，返回表头 + 行对象数组。
function parseTable(text: string, delim: string): Record<string, string>[] {
  const rows: string[][] = [];
  let field = "", row: string[] = [], inQ = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQ) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') inQ = false;
      else field += c;
    } else if (c === '"') inQ = true;
    else if (c === delim) { row.push(field); field = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field); field = "";
      if (row.length > 1 || row[0] !== "") rows.push(row);
      row = [];
    } else field += c;
  }
  if (field !== "" || row.length) { row.push(field); rows.push(row); }
  if (rows.length === 0) return [];
  const header = rows[0];
  return rows.slice(1).map((r) => Object.fromEntries(header.map((h, i) => [h, r[i] ?? ""])));
}

async function walk(dir: string): Promise<string[]> {
  const out: string[] = [];
  let entries;
  try {
    entries = await fs.readdir(dir, { withFileTypes: true });
  } catch {
    return out;
  }
  for (const e of entries) {
    if (e.name.startsWith(".")) continue;
    const full = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...(await walk(full)));
    else out.push(full);
  }
  return out;
}

// 确保解析后的路径仍在 RAW_DIR 内，防止越界读取。
function safeResolve(p: string): string {
  const abs = path.resolve(RAW_DIR, p);
  if (abs !== RAW_DIR && !abs.startsWith(RAW_DIR + path.sep)) {
    throw new Error("路径越界：只允许访问 data/raw/ 内的文件");
  }
  return abs;
}

const server = new McpServer({ name: "research-files", version: "0.1.0" });

server.tool(
  "search_files",
  "在 data/raw 下检索原始资料。可按公司代码限定子目录，按关键词匹配文件名与文本内容。",
  {
    query: z.string().describe("关键词"),
    ticker: z.string().optional().describe("可选：限定到 data/raw/<代码>/"),
  },
  async ({ query, ticker }) => {
    const base = ticker ? path.join(RAW_DIR, ticker) : RAW_DIR;
    const files = await walk(base);
    const q = query.toLowerCase();
    const hits: Array<{ path: string; reason: string }> = [];
    for (const f of files) {
      const rel = path.relative(RAW_DIR, f);
      if (path.basename(f).toLowerCase().includes(q)) {
        hits.push({ path: rel, reason: "文件名匹配" });
        continue;
      }
      if (TEXT_EXT.has(path.extname(f).toLowerCase())) {
        const text = await fs.readFile(f, "utf8");
        const idx = text.toLowerCase().indexOf(q);
        if (idx >= 0) hits.push({ path: rel, reason: `内容匹配: …${text.slice(Math.max(0, idx - 40), idx + 60).replace(/\s+/g, " ")}…` });
      }
    }
    return { content: [{ type: "text", text: JSON.stringify({ query, ticker: ticker ?? null, hits }, null, 2) }] };
  },
);

server.tool(
  "read_raw_file",
  "读取 data/raw 下某个文本文件的内容（只读，限文本类）。二进制文件请用专用解析器处理。",
  { path: z.string().describe("相对 data/raw 的路径，如 600519/notes.md") },
  async ({ path: rel }) => {
    try {
      const abs = safeResolve(rel);
      if (!TEXT_EXT.has(path.extname(abs).toLowerCase())) {
        return { isError: true, content: [{ type: "text", text: "仅支持读取文本类文件（.txt/.md/.json/.csv）" }] };
      }
      const text = await fs.readFile(abs, "utf8");
      return { content: [{ type: "text", text }] };
    } catch (e) {
      return { isError: true, content: [{ type: "text", text: String(e instanceof Error ? e.message : e) }] };
    }
  },
);

server.tool(
  "read_table",
  "读取 data/ 下的 CSV/TSV 表格，解析为 JSON 行数组（表头为键）。",
  { path: z.string().describe("相对 data/ 的路径，如 processed/compare.csv") },
  async ({ path: rel }) => {
    try {
      const abs = path.resolve(DATA_DIR, rel);
      if (abs !== DATA_DIR && !abs.startsWith(DATA_DIR + path.sep)) {
        return { isError: true, content: [{ type: "text", text: "路径越界：只允许访问 data/ 内的文件" }] };
      }
      const ext = path.extname(abs).toLowerCase();
      if (ext !== ".csv" && ext !== ".tsv") {
        return { isError: true, content: [{ type: "text", text: "仅支持 .csv / .tsv" }] };
      }
      const text = await fs.readFile(abs, "utf8");
      const rows = parseTable(text, ext === ".tsv" ? "\t" : ",");
      return { content: [{ type: "text", text: JSON.stringify({ path: rel, count: rows.length, rows }, null, 2) }] };
    } catch (e) {
      return { isError: true, content: [{ type: "text", text: String(e instanceof Error ? e.message : e) }] };
    }
  },
);

server.tool(
  "read_pdf",
  "提取 data/raw 下某个 PDF（研报/财报）的文本，供阅读理解。封装 parse_pdf.py（pypdf）。",
  {
    path: z.string().describe("相对 data/raw 的路径，如 600519/研报.pdf"),
    max_chars: z.number().int().min(0).default(20000).describe("截断字符数，0=不截断"),
  },
  async ({ path: rel, max_chars }) => {
    try {
      const abs = safeResolve(rel);
      if (path.extname(abs).toLowerCase() !== ".pdf") {
        return { isError: true, content: [{ type: "text", text: "仅支持 .pdf；文本类请用 read_raw_file" }] };
      }
      const r = spawnSync(
        "python3",
        [path.join(PROJECT_ROOT, "scripts", "parse_pdf.py"), "--file", abs, "--max-chars", String(max_chars)],
        { cwd: PROJECT_ROOT, encoding: "utf8", maxBuffer: 1024 * 1024 * 32 },
      );
      if (r.status !== 0) {
        return { isError: true, content: [{ type: "text", text: `解析失败：${(r.stderr ?? "").slice(0, 200)}` }] };
      }
      return { content: [{ type: "text", text: r.stdout }] };
    } catch (e) {
      return { isError: true, content: [{ type: "text", text: String(e instanceof Error ? e.message : e) }] };
    }
  },
);

const transport = new StdioServerTransport();
await server.connect(transport);
