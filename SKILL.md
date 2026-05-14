---
name: meme-search
description: |
  多源在线表情包语义搜索技能（策略优化版）。零本地存储，实时抓取主流表情包网站，
  通过智能查询解析 + 多维评分引擎召回最匹配的表情包。
  
  【触发条件】用户消息包含以下任一意图时立即触发：
  - 直接请求表情包："来个表情包"、"找表情"、"斗图"、"发个表情"
  - 带情感的表达："笑死我了"、"气死我了"、"累成狗"、"无语住了"
  - 明确要求在线搜索："从网上找"、"在线搜"、"找个网上的"
  - meme-reply 本地库不匹配时自动 fallback
  
  【使用流程】
  1. 解析用户输入 → 提取 emotion（情感）+ keywords（核心词）
  2. 执行搜索：`python scripts/search.py --query "$用户输入" --limit 5 --json`
  3. 下载并发送：`python scripts/search.py --query "$用户输入" --download --output /tmp/openclaw/memes/meme.gif`
  4. 用 `message action=send filePath="/tmp/openclaw/memes/meme.gif"` 发送给用户
  
  【环境要求】Python 3.8+，requests 库已安装（requirements.txt），无需 API Key。
  【关键约束】下载路径必须在 /tmp/openclaw/ 或 /root/.openclaw/media/ 下才能被 message 工具读取。
  【与 meme-reply 的区别】meme-search 是在线搜索（2-5秒），meme-reply 是本地库（<100ms）。
    用户要求"快点"时用 meme-reply，找最新热梗/特定表情时用 meme-search。
metadata:
  tags: [meme, emoji, sticker, search, online]
---

# Meme Search 🔍 — 在线表情包语义搜索（v2 策略优化版）

**核心理念**：不囤积，只召回。像搜索引擎一样，在需要用表情包时，实时从全网抓取最贴切的那一张。

**v2 升级**：智能查询解析 + 多维评分 + LRU缓存 + 兜底策略 + 多源聚合

---

## 🎯 Agent 环境配置

### 前置依赖

```bash
# Python 3.8+（已内置 requests）
cd ~/.openclaw/workspace/skills/meme-search
pip install -r requirements.txt
```

**requirements.txt 内容**：
```
requests>=2.28.0
```

### 环境变量

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `MEME_SEARCH_TIMEOUT` | `10` | 单次源请求超时（秒） |
| `MEME_SEARCH_CACHE_TTL` | `300` | 缓存过期时间（秒） |
| `MEME_SEARCH_CACHE_SIZE` | `50` | LRU 缓存容量（条） |

### 无需配置

- ❌ 不需要 API Key
- ❌ 不需要登录/授权
- ❌ 不需要本地表情包库
- ✅ 纯网络请求，零存储依赖

---

## 🚀 Agent 使用说明

### 快速调用（推荐）

```bash
cd ~/.openclaw/workspace/skills/meme-search/scripts

# 1. 搜索（返回 JSON 结果）
python search.py --query "用户原始输入" --limit 5 --json

# 2. 搜索并下载 Top-1
python search.py --query "用户原始输入" --download --output /tmp/openclaw/memes/meme.gif

# 3. 发送给用户
message action=send filePath="/tmp/openclaw/memes/meme.gif" message="找到了这个 👆"
```

### 参数速查

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--query` / `-q` | str | 是* | — | 自然语言查询（推荐） |
| `--keyword` / `-k` | str | 是* | — | 搜索关键词（与 query 二选一） |
| `--emotion` / `-e` | str | 否 | auto | 情感标签（happy/sad/angry/...） |
| `--limit` / `-l` | int | 否 | 5 | 返回结果数量上限 |
| `--sources` / `-s` | str | 否 | all | 指定数据源（逗号分隔） |
| `--trending` | flag | 否 | false | 热门表情列表模式 |
| `--hot-sets` | flag | 否 | false | 流行表情包组（套图）模式 |
| `--page` / `-p` | int | 否 | 1 | 分页页码（trending/hot-sets 模式） |
| `--download` / `-d` | flag | 否 | false | 下载 Top-1 到本地 |
| `--output` / `-o` | str | 否 | — | 下载路径（必须在 /tmp/openclaw/ 下） |
| `--json` / `-j` | flag | 否 | false | JSON 格式输出 |
| `--no-cache` | flag | 否 | false | 禁用缓存 |
| `--no-fallback` | flag | 否 | false | 禁用兜底策略 |

*query 和 keyword 至少提供一个

### 情感标签映射

Agent 解析用户输入时，将以下词映射到对应情感：

| 情感 | 中文关键词 | 英文关键词 | 热梗映射 |
|------|-----------|-----------|---------|
| happy | 开心、哈哈、笑、棒 | happy, joy, excited | 绝绝子、yyds、666 |
| sad | 难过、伤心、哭、emo | sad, upset, depressed | 破防、扎心、泪目 |
| angry | 生气、愤怒、暴躁 | angry, mad, furious | — |
| confused | 无语、疑惑、懵逼 | confused, puzzled | — |
| surprised | 惊讶、震惊、卧槽 | surprised, shocked, wow | — |
| tired | 累、疲惫、困、躺平 | tired, exhausted, sleepy | 不想上班、周一 |
| love | 爱、喜欢、心动 | love, adore, crush | — |
| sarcastic | 嘲讽、讽刺、阴阳 | — | 啊对对对、典、急 |
| awkward | 尴尬、社死、汗颜 | — | 我真的会谢、蚌埠住了 |
| neutral | — | — | 无情感词时默认 |

### 三种召回模式

meme-search 支持三种召回方式，Agent 根据用户输入自动选择：

| 模式 | 触发方式 | 数据源 | 说明 |
|------|---------|--------|------|
| **关键词搜索** | 默认 | fabiaoqing + sogou | 关键词 → 搜索页 → 解析结果 |
| **热门表情** | `--trending` 或用户说"热门" | fabiaoqing | 热门表情列表页（360页） |
| **表情包组** | `--hot-sets` 或用户说"一组"/"套图" | fabiaoqing | 流行表情包组页（3323页） |

**自动检测关键词**：
- "热门"、"hot"、"trending"、"最火的" → 自动切换 trending 模式
- "套图"、"一组"、"表情包组"、"合集" → 自动切换 hot_sets 模式

### 完整调用示例

**场景 A：用户说"加班累成狗了，来个表情包"**

```bash
# Step 1: 搜索
python scripts/search.py --query "加班累成狗了，来个表情包" --limit 5 --json

# 输出：
# {
#   "success": true,
#   "query": "加班累成狗了，来个表情包",
#   "results": [
#     {"url": "https://...", "title": "加班累成狗", "source": "fabiaoqing", "score": 76.0, "format": "jpg"},
#     ...
#   ],
#   "meta": {"parsed": {"emotion": "tired", "keywords": ["加班累成狗"]}, "from_cache": false}
# }

# Step 2: 下载 Top-1
python scripts/search.py --query "加班累成狗了，来个表情包" --download --output /tmp/openclaw/memes/meme.jpg

# Step 3: 发送
message action=send filePath="/tmp/openclaw/memes/meme.jpg" message="社畜专属表情 🐶"
```

---

## 🏗️ 与 meme-reply 的区别与边界

| 维度 | meme-reply | meme-search |
|------|-----------|-------------|
| **存储** | 本地 5000+ 表情包库 | **零本地存储**，纯在线 |
| **时效** | 固定，不会自动更新 | **实时**，最新热梗 |
| **覆盖** | 有限的库内内容 | **全网**，多源聚合 |
| **速度** | 快（<100ms） | 2-5秒（含缓存加速） |
| **依赖** | 零外部依赖 | 依赖表情包网站可用性 |

### 选择指南

- **日常对话、用户要求"快点"** → 用 `meme-reply`
- **最新热梗、特定场景、本地没有** → 用 `meme-search`
- **meme-reply 本地匹配不满意** → 自动 fallback 到 `meme-search`

---

## ⚙️ 架构设计

```
用户输入（自然语言）
    ↓
智能查询解析 → {emotion, keywords, search_terms[(term, weight)]}
    ↓
LRU 缓存检查（5分钟TTL）
    ↓
带权重的并行搜索（每源最多3词）
    ├── 发表情网 (fabiaoqing.com) ──┐
    └── 搜狗表情 (pic.sogou.com) ───┘ → 聚合结果
    ↓
去重 + 多维评分排序
    （相关性40% + 情感20% + 时效15% + 质量15% + 来源10%）
    ↓
兜底策略（结果不足时自动泛化）
    ↓
Top-K 结果 → 下载 → 发送
    ↓
写入缓存
```

---

## 📊 核心策略优化（v2）

### 1. 智能查询解析

**关键词提取**：
- 短查询（2-8字）：直接保留原句
- 长查询（>8字）：提取2-4字核心词组（含情感词/场景词优先）
- 避免贪婪匹配导致语义丢失

**搜索词扩展**（保守策略）：

| 扩展类型 | 权重 | 限制 | 示例 |
|----------|------|------|------|
| 原词 | 1.0 | 必搜 | "累成狗" |
| 核心短词 | 0.8 | 最多1个 | "累成" |
| 同义词 | 0.6 | 最多2个 | "狗狗" → "修勾" |
| 场景扩展 | 0.5 | 最多2个 | "加班" → "996" |
| 情感词 | 0.5 | 最多2个 | "happy" → "开心" |

### 2. 多维评分引擎

| 维度 | 权重 | 说明 |
|------|------|------|
| **相关性** | 40% | 标题/标签/URL 与搜索词的匹配度 |
| **情感匹配** | 20% | 与查询情感的匹配度 |
| **时效性** | 15% | 通过 URL 日期特征推断新鲜度 |
| **图片质量** | 15% | 格式偏好（GIF优先）、尺寸暗示 |
| **来源质量** | 10% | 数据源可靠性评分 |

### 3. LRU 缓存

- **容量**：50 条
- **TTL**：5 分钟
- **Key**：query + emotion + sources 的 MD5
- **效果**：同 query 5 分钟内复用结果，省去网络请求

### 4. 兜底策略

**触发条件**：有效结果 < 3 条

**兜底逻辑**：
1. 提取查询的情感标签
2. 生成兜底搜索词：`{情感词}表情包` 或 `{核心字}表情包`
3. 执行泛化搜索，补充结果

---

## 🌐 数据源

| 源 | 域名 | 类型 | 语言 | 稳定性 | 实现方式 | 召回方式 |
|----|------|------|------|--------|---------|---------|
| 发表情网 | fabiaoqing.com | 静态图/GIF | 中文 | ⭐⭐⭐⭐ | HTML 解析 | 搜索 + 热门 + 套图 |
| 搜狗表情 | pic.sogou.com | 静态图/GIF | 中文 | ⭐⭐⭐⭐ | JSON 注入点解析 | 搜索 |

**未来可扩展**：GIPHY、Tenor、Bilibili 表情、微信表情等（需 API Key）。

---

## 🛠️ 扩展开发

### 添加新数据源

1. 在 `scripts/sources/` 下新建 `{source_name}.py`
2. 实现 `search(keyword, limit) -> List[Dict]` 方法
3. 在 `search.py` 的 `SOURCE_MAP` 中注册

### 数据源接口规范

```python
class MySource:
    NAME = "source_name"
    def search(self, keyword: str, limit: int) -> List[Dict]:
        """Returns: [{"url": str, "title": str, "source": str, ...}]"""
```

---

## ⚠️ 错误处理指南

### 防盗链问题（重要！）

表情包网站的图床有 **Referer 防盗链**机制，直接下载图片 URL 会返回 403。

**解决方案**：下载时必须带上对应源的 Referer 头：

| 数据源 | Referer | 防盗链强度 |
|--------|---------|-----------|
| 发表情网 | `https://fabiaoqing.com/` | ⭐⭐⭐⭐⭐ 严格 |
| 搜狗表情 | `https://pic.sogou.com/` | ⭐⭐⭐ 中等 |

**正确下载方式**（已内置在 `--download` 参数中）：

```python
import requests

referer_map = {
    "fabiaoqing": "https://fabiaoqing.com/",
    "sogou": "https://pic.sogou.com/",
}

headers = {
    "User-Agent": "Mozilla/5.0 ...",
    "Referer": referer_map.get(source, "https://www.google.com/"),
}

r = requests.get(url, headers=headers)
```

⚠️ **不要用 `urllib.request.urlretrieve()`** —— 它不带 Referer 头，会被 fabiaoqing 的图床拒绝。

### Agent 遇到以下情况时的处理：

| 情况 | 现象 | 处理方式 |
|------|------|---------|
| **源返回 503** | fabiaoqing 限流 | 其他源继续工作，自动降级 |
| **所有源不可用** | 全部请求失败 | 触发兜底策略，或提示用户"网络不可用" |
| **空结果** | results=[] | 自动泛化搜索词重试 |
| **下载失败** | 图片无法获取（403）| 检查 Referer 头是否正确，尝试下一个源 |
| **路径无效** | filePath 不在允许目录 | 确保输出到 /tmp/openclaw/ 下 |

---

## 📁 零存储承诺

- ❌ 没有 `library/` 目录
- ❌ 不缓存图片文件（除非 `--download` 临时下载）
- ❌ 不持久化搜索索引（内存缓存 5 分钟自动过期）
- ✅ 纯运行时抓取，用完即走
- ✅ `/tmp/openclaw/memes` 下的临时文件可被系统自动清理

---

_像搜索引擎一样思考，像狙击手一样精准。🔍🎯_
