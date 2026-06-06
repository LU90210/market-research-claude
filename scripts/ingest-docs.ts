#!/usr/bin/env node
// 导入原始资料到 data/raw/<代码>/，并维护一份清单（manifest）。
// 用法：
//   node scripts/ingest-docs.ts --ticker 600519 --src ~/Downloads/茅台2024年报.pdf
//   node scripts/ingest-docs.ts --ticker 600519 --src ~/Downloads/maotai_docs/   (整目录)
// akshare 已覆盖结构化数字；这里只搬运非结构化原文（财报/公告/研报/剪报）。

import { promises as fs } from "node:fs";
import * as path from "node:path";
import * as os from "node:os";

interface Args { ticker: string; src: string; }

function parseArgs(): Args {
  const a = process.argv.slice(2);
  const get = (k: string): string | undefined => {
    const i = a.indexOf(k);
    return i >= 0 ? a[i + 1] : undefined;
  };
  const ticker = get("--ticker");
  const src = get("--src");
  if (!ticker || !src) {
    console.error("用法: node scripts/ingest-docs.ts --ticker <代码> --src <文件或目录>");
    process.exit(1);
  }
  return { ticker, src: src.replace(/^~(?=$|\/)/, os.homedir()) };
}

async function listFiles(src: string): Promise<string[]> {
  const stat = await fs.stat(src);
  if (stat.isFile()) return [src];
  const entries = await fs.readdir(src, { withFileTypes: true });
  return entries.filter((e) => e.isFile()).map((e) => path.join(src, e.name));
}

async function main(): Promise<void> {
  const { ticker, src } = parseArgs();
  const destDir = path.join("data", "raw", ticker);
  await fs.mkdir(destDir, { recursive: true });

  const files = await listFiles(src);
  const manifestPath = path.join(destDir, "_manifest.json");
  let manifest: Array<Record<string, unknown>> = [];
  try {
    manifest = JSON.parse(await fs.readFile(manifestPath, "utf8"));
  } catch {
    manifest = [];
  }

  for (const f of files) {
    const base = path.basename(f);
    const dest = path.join(destDir, base);
    await fs.copyFile(f, dest);
    const st = await fs.stat(dest);
    manifest.push({
      file: base,
      bytes: st.size,
      source: f,
      ingested_at: new Date().toISOString(),
    });
    console.log(`导入: ${base} (${st.size} bytes) → ${dest}`);
  }

  await fs.writeFile(manifestPath, JSON.stringify(manifest, null, 2), "utf8");
  console.log(`完成。共 ${files.length} 个文件，清单: ${manifestPath}`);
}

main().catch((e) => {
  console.error("ingest 失败:", e instanceof Error ? e.message : e);
  process.exit(1);
});
