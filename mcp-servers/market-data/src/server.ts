#!/usr/bin/env node
// 行情/财务/公告数据 MCP server。
// 设计：不重写取数逻辑，而是封装已验证的 Python 脚本 scripts/akshare_fetch.py，
// 保证数据单一来源（akshare → Sina 行情 + 百度估值 + 财务摘要 + 公告）。
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { spawnSync } from "node:child_process";
import * as path from "node:path";
import { fileURLToPath } from "node:url";

// server.ts 在 mcp-servers/market-data/src/ 下，项目根回退三级。
const PROJECT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..");

function runFetch(args: string[]): string {
  const r = spawnSync("python3", [path.join("scripts", "akshare_fetch.py"), ...args], {
    cwd: PROJECT_ROOT,
    encoding: "utf8",
    maxBuffer: 1024 * 1024 * 32,
  });
  if (r.error) throw new Error(`无法启动 python3: ${r.error.message}`);
  if (r.status !== 0) throw new Error(`akshare_fetch 退出码 ${r.status}: ${(r.stderr ?? "").slice(0, 300)}`);
  return r.stdout;
}

function fetchTicker(ticker: string, periods: number): string {
  return runFetch(["--ticker", ticker, "--periods", String(periods)]);
}

const server = new McpServer({ name: "market-data", version: "0.1.0" });

server.tool(
  "get_market_data",
  "获取一只 A 股的行情快照、近 N 期财务摘要和最近公告（封装 akshare_fetch.py，返回 JSON）。",
  { ticker: z.string().describe("A 股代码，如 600519"), periods: z.number().int().min(1).max(20).default(8).describe("保留最近几个报告期") },
  async ({ ticker, periods }) => {
    try {
      const json = fetchTicker(ticker, periods);
      return { content: [{ type: "text", text: json }] };
    } catch (e) {
      return { isError: true, content: [{ type: "text", text: String(e instanceof Error ? e.message : e) }] };
    }
  },
);

server.tool(
  "get_stock_news",
  "获取一只 A 股的最近个股新闻（标题/时间/来源/链接 + 摘要），来源 akshare stock_news_em。",
  { ticker: z.string().describe("A 股代码，如 600519") },
  async ({ ticker }) => {
    try {
      const json = runFetch(["--ticker", ticker, "--sections", "news"]);
      const news = JSON.parse(json).news ?? [];
      return { content: [{ type: "text", text: JSON.stringify(news, null, 2) }] };
    } catch (e) {
      return { isError: true, content: [{ type: "text", text: String(e instanceof Error ? e.message : e) }] };
    }
  },
);

const transport = new StdioServerTransport();
await server.connect(transport);
