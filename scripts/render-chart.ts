#!/usr/bin/env node
// 生成简单的价格走势 SVG 图（无第三方依赖）。
// 取数复用 Python 脚本 akshare_fetch.py 的 quote.price.recent_5d。
// 用法： node scripts/render-chart.ts --ticker 600519 [--out data/processed/600519-price.svg]

import { promises as fs } from "node:fs";
import * as path from "node:path";
import { spawnSync } from "node:child_process";

interface Pt { date: string; close: number; }

function getPrices(ticker: string): Pt[] {
  const r = spawnSync("python3", ["scripts/akshare_fetch.py", "--ticker", ticker], {
    encoding: "utf8",
    maxBuffer: 1024 * 1024 * 16,
  });
  if (r.status !== 0) throw new Error(`akshare_fetch 失败: ${r.stderr?.slice(0, 200)}`);
  const data = JSON.parse(r.stdout);
  const recent = data?.quote?.price?.recent_5d;
  if (!Array.isArray(recent)) throw new Error("未取到 recent_5d 价格序列");
  return recent.map((d: Record<string, unknown>) => ({
    date: String(d.date).slice(0, 10),
    close: Number(d.close),
  }));
}

function renderSvg(ticker: string, pts: Pt[]): string {
  const W = 640, H = 320, pad = 48;
  const xs = pts.map((_, i) => pad + (i * (W - 2 * pad)) / Math.max(1, pts.length - 1));
  const closes = pts.map((p) => p.close);
  const min = Math.min(...closes), max = Math.max(...closes);
  const span = max - min || 1;
  const y = (v: number): number => H - pad - ((v - min) / span) * (H - 2 * pad);
  const line = pts.map((p, i) => `${i === 0 ? "M" : "L"}${xs[i].toFixed(1)},${y(p.close).toFixed(1)}`).join(" ");
  const dots = pts
    .map((p, i) => `<circle cx="${xs[i].toFixed(1)}" cy="${y(p.close).toFixed(1)}" r="3" fill="#2563eb"/>`)
    .join("");
  const labels = pts
    .map((p, i) => `<text x="${xs[i].toFixed(1)}" y="${(H - pad + 18).toFixed(1)}" font-size="10" text-anchor="middle" fill="#555">${p.date.slice(5)}</text>`)
    .join("");
  const priceLabels = pts
    .map((p, i) => `<text x="${xs[i].toFixed(1)}" y="${(y(p.close) - 8).toFixed(1)}" font-size="10" text-anchor="middle" fill="#111">${p.close}</text>`)
    .join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
  <rect width="${W}" height="${H}" fill="#fff"/>
  <text x="${pad}" y="28" font-size="15" font-weight="bold" fill="#111">${ticker} 近 ${pts.length} 日收盘价</text>
  <path d="${line}" fill="none" stroke="#2563eb" stroke-width="2"/>
  ${dots}${priceLabels}${labels}
  <text x="${W - pad}" y="28" font-size="10" text-anchor="end" fill="#999">数据来源 akshare/sina · 仅供研究</text>
</svg>`;
}

async function main(): Promise<void> {
  const a = process.argv.slice(2);
  const ticker = a[a.indexOf("--ticker") + 1];
  if (!ticker || a.indexOf("--ticker") < 0) {
    console.error("用法: node scripts/render-chart.ts --ticker <代码> [--out <路径>]");
    process.exit(1);
  }
  const outArg = a.indexOf("--out") >= 0 ? a[a.indexOf("--out") + 1] : path.join("data", "processed", `${ticker}-price.svg`);
  await fs.mkdir(path.dirname(outArg), { recursive: true });
  const pts = getPrices(ticker);
  await fs.writeFile(outArg, renderSvg(ticker, pts), "utf8");
  console.log(`图表已生成: ${outArg} (${pts.length} 个数据点)`);
}

main().catch((e) => {
  console.error("render-chart 失败:", e instanceof Error ? e.message : e);
  process.exit(1);
});
