#!/usr/bin/env node
// 扫描 data/raw/**，为本地原文建立一个轻量关键词索引到 data/index/index.json。
// 供检索"哪份文件提到了某个关键词"。文本类（txt/md/json）抽取片段；
// 二进制类（pdf/docx 等）只登记元信息（全文解析留待后续接专用解析器）。
// 用法： node scripts/build-index.ts

import { promises as fs } from "node:fs";
import * as path from "node:path";
import { spawnSync } from "node:child_process";

const RAW_DIR = path.join("data", "raw");
const INDEX_DIR = path.join("data", "index");
const TEXT_EXT = new Set([".txt", ".md", ".json", ".csv"]);

// PDF 用 parse_pdf.py 抽文本；失败返回空串（降级为元信息登记）。
function extractPdf(file: string): string {
  const r = spawnSync("python3", ["scripts/parse_pdf.py", "--file", file, "--max-chars", "20000"], {
    encoding: "utf8",
    maxBuffer: 1024 * 1024 * 32,
  });
  return r.status === 0 ? r.stdout : "";
}

interface IndexEntry {
  ticker: string;
  file: string;
  path: string;
  bytes: number;
  type: "text" | "pdf" | "binary";
  keywords: string[];
  snippet: string;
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
    if (e.name.startsWith(".") || e.name === "_manifest.json") continue;
    const full = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...(await walk(full)));
    else out.push(full);
  }
  return out;
}

// 极简关键词抽取：取中文 2-4 字片段与英文词的高频项。
function topKeywords(text: string, n = 15): string[] {
  const counts = new Map<string, number>();
  const en = text.toLowerCase().match(/[a-z]{3,}/g) ?? [];
  for (const w of en) counts.set(w, (counts.get(w) ?? 0) + 1);
  const zh = text.match(/[一-龥]{2,4}/g) ?? [];
  for (const w of zh) counts.set(w, (counts.get(w) ?? 0) + 1);
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([w]) => w);
}

async function main(): Promise<void> {
  await fs.mkdir(INDEX_DIR, { recursive: true });
  const files = await walk(RAW_DIR);
  const index: IndexEntry[] = [];

  for (const f of files) {
    const rel = path.relative(RAW_DIR, f);
    const ticker = rel.split(path.sep)[0] ?? "";
    const ext = path.extname(f).toLowerCase();
    const st = await fs.stat(f);
    let text = "";
    if (TEXT_EXT.has(ext)) {
      text = await fs.readFile(f, "utf8");
    } else if (ext === ".pdf") {
      text = extractPdf(f);
    }
    if (text) {
      index.push({
        ticker,
        file: path.basename(f),
        path: f,
        bytes: st.size,
        type: ext === ".pdf" ? "pdf" : "text",
        keywords: topKeywords(text),
        snippet: text.replace(/\s+/g, " ").slice(0, 300),
      });
    } else {
      index.push({
        ticker,
        file: path.basename(f),
        path: f,
        bytes: st.size,
        type: "binary",
        keywords: [],
        snippet: `(未抽取全文：${path.basename(f)})`,
      });
    }
  }

  const outPath = path.join(INDEX_DIR, "index.json");
  await fs.writeFile(
    outPath,
    JSON.stringify({ built_at: new Date().toISOString(), count: index.length, entries: index }, null, 2),
    "utf8",
  );
  console.log(`索引完成：${index.length} 个文件 → ${outPath}`);
}

main().catch((e) => {
  console.error("build-index 失败:", e instanceof Error ? e.message : e);
  process.exit(1);
});
