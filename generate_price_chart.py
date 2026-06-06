#!/usr/bin/env python3
import json
from datetime import datetime

# 近 5 日价格数据
price_data = [
    {"date": "2026-05-27", "open": 1268.02, "high": 1319.0, "low": 1250.1, "close": 1303.0},
    {"date": "2026-05-28", "open": 1290.0, "high": 1304.0, "low": 1271.0, "close": 1275.98},
    {"date": "2026-05-29", "open": 1270.6, "high": 1329.0, "low": 1270.0, "close": 1326.0},
    {"date": "2026-06-01", "open": 1327.0, "high": 1327.0, "low": 1301.31, "close": 1309.6},
    {"date": "2026-06-02", "open": 1306.0, "high": 1326.36, "low": 1301.0, "close": 1307.22},
]

# SVG parameters
WIDTH = 1000
HEIGHT = 600
MARGIN_LEFT = 80
MARGIN_RIGHT = 40
MARGIN_TOP = 40
MARGIN_BOTTOM = 60

chart_width = WIDTH - MARGIN_LEFT - MARGIN_RIGHT
chart_height = HEIGHT - MARGIN_TOP - MARGIN_BOTTOM

# Calculate price range
prices = []
for day in price_data:
    prices.extend([day['high'], day['low'], day['open'], day['close']])

min_price = min(prices)
max_price = max(prices)
price_range = max_price - min_price
min_price = min_price - price_range * 0.05
max_price = max_price + price_range * 0.05
price_range = max_price - min_price

# Bar width and spacing
bar_width = chart_width / len(price_data) * 0.7
bar_spacing = chart_width / len(price_data)

# Create SVG
svg_lines = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">',
    '<defs>',
    '<style>',
    'text { font-family: Arial, sans-serif; font-size: 12px; }',
    '.title { font-size: 20px; font-weight: bold; }',
    '.label { font-size: 11px; fill: #666; }',
    '.grid-line { stroke: #e0e0e0; stroke-width: 1; }',
    '.axis-line { stroke: #333; stroke-width: 2; }',
    '</style>',
    '</defs>',

    # Title
    f'<text x="{WIDTH/2}" y="25" text-anchor="middle" class="title">贵州茅台（600519）近5日价格走势</text>',

    # Grid lines and price labels (Y-axis)
]

# Y-axis grid lines
for i in range(6):
    y_ratio = i / 5
    y_pos = MARGIN_TOP + chart_height * (1 - y_ratio)
    price_val = min_price + price_range * y_ratio
    svg_lines.append(f'<line x1="{MARGIN_LEFT}" y1="{y_pos}" x2="{WIDTH-MARGIN_RIGHT}" y2="{y_pos}" class="grid-line"/>')
    svg_lines.append(f'<text x="{MARGIN_LEFT-10}" y="{y_pos+4}" text-anchor="end" class="label">{price_val:.0f}</text>')

# X-axis
svg_lines.append(f'<line x1="{MARGIN_LEFT}" y1="{MARGIN_TOP + chart_height}" x2="{WIDTH-MARGIN_RIGHT}" y2="{MARGIN_TOP + chart_height}" class="axis-line"/>')
svg_lines.append(f'<line x1="{MARGIN_LEFT}" y1="{MARGIN_TOP}" x2="{MARGIN_LEFT}" y2="{MARGIN_TOP + chart_height}" class="axis-line"/>')

# Y-axis label
svg_lines.append(f'<text x="20" y="50" text-anchor="middle" transform="rotate(-90 20 50)" class="label">股价(元/股)</text>')

# Plot candlesticks and close line
close_points = []

for idx, day in enumerate(price_data):
    x_center = MARGIN_LEFT + bar_spacing * (idx + 0.5)

    # Calculate y positions
    def price_to_y(price):
        return MARGIN_TOP + chart_height * (1 - (price - min_price) / price_range)

    high_y = price_to_y(day['high'])
    low_y = price_to_y(day['low'])
    open_y = price_to_y(day['open'])
    close_y = price_to_y(day['close'])

    # High-low line (wick)
    svg_lines.append(f'<line x1="{x_center}" y1="{high_y}" x2="{x_center}" y2="{low_y}" stroke="#333" stroke-width="1"/>')

    # Open-close rectangle (body)
    body_top = min(open_y, close_y)
    body_height = abs(close_y - open_y)

    if day['close'] >= day['open']:
        # Green (up)
        color = '#2ecc71'
    else:
        # Red (down)
        color = '#e74c3c'

    if body_height < 2:
        body_height = 2

    svg_lines.append(f'<rect x="{x_center - bar_width/2}" y="{body_top}" width="{bar_width}" height="{body_height}" fill="{color}" stroke="#333" stroke-width="0.5"/>')

    # Close price point for line chart
    close_points.append((x_center, close_y))

    # Date label
    date_str = day['date'].split('-')[2]  # Just day of month
    svg_lines.append(f'<text x="{x_center}" y="{MARGIN_TOP + chart_height + 20}" text-anchor="middle" class="label">{date_str}</text>')

# Plot close price line
svg_lines.append('<polyline points="')
for x, y in close_points:
    svg_lines[-1] += f'{x},{y} '
svg_lines[-1] += '" fill="none" stroke="#f39c12" stroke-width="2"/>'

# Legend
legend_x = WIDTH - MARGIN_RIGHT - 180
legend_y = MARGIN_TOP + 20
svg_lines.append(f'<rect x="{legend_x}" y="{legend_y}" width="170" height="80" fill="white" stroke="#ddd" stroke-width="1"/>')
svg_lines.append(f'<rect x="{legend_x+10}" y="{legend_y+10}" width="12" height="12" fill="#2ecc71"/>')
svg_lines.append(f'<text x="{legend_x+30}" y="{legend_y+20}" class="label">上涨</text>')
svg_lines.append(f'<rect x="{legend_x+10}" y="{legend_y+30}" width="12" height="12" fill="#e74c3c"/>')
svg_lines.append(f'<text x="{legend_x+30}" y="{legend_y+40}" class="label">下跌</text>')
svg_lines.append(f'<line x1="{legend_x+10}" y1="{legend_y+55}" x2="{legend_x+22}" y2="{legend_y+55}" stroke="#f39c12" stroke-width="2"/>')
svg_lines.append(f'<text x="{legend_x+30}" y="{legend_y+60}" class="label">收盘价</text>')

# Data source
svg_lines.append(f'<text x="{MARGIN_LEFT}" y="{HEIGHT-10}" class="label" fill="#999">数据来源：akshare/新浪股票日线</text>')

svg_lines.append('</svg>')

# Write SVG file
output_path = '/Users/a90210/projects/market-research-claude/data/processed/600519-price.svg'
with open(output_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(svg_lines))

print(f"SVG chart saved to: {output_path}")
