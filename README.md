# Meme Search 🔍 — 多源在线表情包语义搜索

"表情包不囤积，只召回。像搜索引擎一样，在需要用的时候，实时从全网抓取最贴切的那一张。"

[数据源](#数据源) · [安装](#安装) · [使用](#使用) · [效果示例](#效果示例) · [架构](#架构) · [扩展开发](#扩展开发)

---

## 为什么需要这个？

你本地的表情包库永远追不上网络热梗的速度。

- "绝绝子"火了三周，你的库里有吗？
- "我真的会谢"刷屏的时候，你还在翻三年前的表情包？
- 用户说"来个社畜专用表情"，你的库里只有"开心"和"难过"？

**Meme Search** 不做囤积，只做召回。像 Google 一样，你需要的时候它去全网搜，不需要的时候不占你一寸磁盘。

---

## 数据源

| 源 | 域名 | 类型 | 稳定性 | 实现方式 |
|----|------|------|--------|---------|
| 发表情网 | fabiaoqing.com | 静态图/GIF | ⭐⭐⭐⭐ | HTML 解析 |

| 搜狗表情 | pic.sogou.com | 静态图/GIF | ⭐⭐⭐⭐ | JSON 注入点解析 |

**无需 API Key，零存储，纯网络请求。**

---

## 安装

### 方式一：OpenClaw 项目安装

```bash
cd ~/.openclaw/workspace/skills
git clone https://github.com/your-org/meme-search.git
cd meme-search
pip install -r requirements.txt
```

### 方式二：Claude Code 项目安装

```bash
mkdir -p .claude/skills
git clone https://github.com/your-org/meme-search.git .claude/skills/meme-search
cd .claude/skills/meme-search
pip install -r requirements.txt
```

### 依赖

- Python 3.8+
- requests >= 2.28.0

```bash
pip install -r requirements.txt
```

---

## 使用

### 命令行

```bash
cd scripts

# 自然语言搜索（推荐）
python search.py --query "加班累成狗" --limit 5 --json

# 带情感标签搜索
python search.py --query "气死我了" --emotion angry --limit 3 --json

# 搜索并下载 Top-1
python search.py --query "笑死我了" --download --output /tmp/meme.gif

# 禁用缓存（强制重新搜索）
python search.py --query "开心" --no-cache
```

### Agent 调用

在 OpenClaw / Claude Code 中，Agent 会自动识别用户意图并调用：

**场景一：日常斗图**

```
用户 > 来个开心的表情包
Agent > [调用 search.py --query "来个开心的表情包" --limit 5]
Agent > 找到了这个 👆 [发送图片]
```

**场景二：社畜专属**

```
用户 > 加班累成狗了
Agent > [调用 search.py --query "加班累成狗" --limit 3]
Agent > 社畜专属 🐶 [发送图片]
```

**场景三：网络热梗**

```
用户 > 我真的会谢
Agent > [调用 search.py --query "我真的会谢" --limit 3]
Agent > 栓Q [发送图片]
```

**场景四：英文查询**

```
用户 > I'm so sad today
Agent > [调用 search.py --query "I'm so sad today" --limit 3]
Agent > [发送 sad 表情包]
```

---

## 效果示例

### 测试数据（20个用例）

| 查询 | 情感 | 得分 | 来源 | 结果 |
|------|------|------|------|------|
| "加班累成狗" | tired | 76.0 | fabiaoqing | ✅ 精确匹配 |
| "笑死我了哈哈哈哈" | happy | 76.0 | fabiaoqing | ✅ 精确匹配 |
| "被老板气到了" | angry | 68.0 | fabiaoqing | ✅ 精确匹配 |
| "又是周一不想上班" | tired | 60.0 | fabiaoqing | ✅ 语义匹配 |
| "来个热门表情" | — | — | fabiaoqing | ✅ trending 模式 |
| "来一组打工人表情包" | — | — | fabiaoqing | ✅ hot_sets 模式 |
| "我真的会谢" | awkward | 75.5 | fabiaoqing | ✅ 热梗识别 |
| "happy" | happy | 70.5 | fabiaoqing | ✅ 英文映射 |
| "绝绝子" | happy | 53.5 | fabiaoqing | ✅ 热梗识别 |

**情感解析准确率：100%（20/20）**

---

## 架构

### 核心流程

```
用户输入（自然语言）
    ↓
智能查询解析 → {emotion, keywords, search_terms[(term, weight)]}
    ↓
LRU 缓存检查（5分钟TTL）
    ↓
带权重的并行搜索（每源最多3词）
    ├── 发表情网 (fabiaoqing.com) ──┐
    │   ├── 关键词搜索 (search)
    │   ├── 热门表情列表 (trending)
    │   └── 流行表情包组 (hot_sets)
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

### 智能查询解析

**关键词提取**：
- 短查询（2-8字）：直接保留原句
- 长查询（>8字）：提取2-4字核心词组（含情感词/场景词优先）
- 避免贪婪匹配导致语义丢失

**情感映射**：

| 情感 | 中文关键词 | 英文关键词 | 热梗映射 |
|------|-----------|-----------|---------|
| happy | 开心、哈哈、笑 | happy, joy | 绝绝子、yyds |
| sad | 难过、伤心、emo | sad, upset | 破防、扎心 |
| angry | 生气、愤怒、暴躁 | angry, mad | — |
| confused | 无语、疑惑、懵逼 | confused | — |
| tired | 累、疲惫、困、躺平 | tired, exhausted | 不想上班 |
| awkward | 尴尬、社死、汗颜 | — | 我真的会谢 |
| sarcastic | 嘲讽、讽刺、阴阳 | — | 啊对对对 |

### 多维评分引擎

| 维度 | 权重 | 说明 |
|------|------|------|
| **相关性** | 40% | 标题/标签/URL 与搜索词的匹配度 |
| **情感匹配** | 20% | 与查询情感的匹配度 |
| **时效性** | 15% | 通过 URL 日期特征推断新鲜度 |
| **图片质量** | 15% | 格式偏好（GIF优先）、尺寸暗示 |
| **来源质量** | 10% | 数据源可靠性评分 |

---

## 目录结构

```
meme-search/
├── SKILL.md                    # Agent 行为指令（OpenClaw/Claude Code 标准）
├── README.md                   # 本文件
├── REVIEW.md                   # 审查报告
├── requirements.txt            # Python 依赖
├── config.json                 # 技能配置
├── evals/
│   └── evals.json              # 评估用例（15个）
├── scripts/
│   ├── search.py               # 主入口：搜索 + 下载
│   ├── strategy.py             # 策略引擎：解析 + 评分 + 缓存 + 兜底
│   ├── batch_test.py           # 批量召回测试
│   ├── utils.py                # 工具函数
│   └── sources/
│       ├── __init__.py         # 源注册
│       ├── fabiaoqing.py       # 发表情网数据源

│       └── sogou_emoji.py      # 搜狗表情数据源
└── .learnings/                 # 学习记录
```

---

## 扩展开发

### 添加新数据源

1. 在 `scripts/sources/` 下新建 `{source_name}.py`
2. 实现 `search(keyword, limit) -> List[Dict]` 方法
3. 在 `search.py` 的 `SOURCE_MAP` 中注册

```python
class MySource:
    NAME = "source_name"
    def search(self, keyword: str, limit: int) -> List[Dict]:
        """Returns: [{"url": str, "title": str, "source": str, ...}]"""
```

### 支持的扩展方向

- [ ] **格式过滤**：`--format gif` 只返回 GIF
- [ ] **图片元信息**：返回 width/height/file_size
- [ ] **更多数据源**：百度图片、微博表情、微信表情
- [ ] **用户反馈**：记录点击数据优化排序
- [ ] **预加载**：定时预热热门搜索词缓存

---

## 与 meme-reply 的区别

| 维度 | meme-reply | meme-search |
|------|-----------|-------------|
| **存储** | 本地 5000+ 表情包库 | **零本地存储**，纯在线 |
| **时效** | 固定，不会自动更新 | **实时**，最新热梗 |
| **覆盖** | 有限的库内内容 | **全网**，多源聚合 + 热门列表 + 套图 |
| **速度** | 快（<100ms） | 2-5秒（含缓存加速） |
| **依赖** | 零外部依赖 | 依赖表情包网站可用性 |

**选择建议**：
- 日常对话、用户要求"快点" → **meme-reply**
- 最新热梗、特定场景、本地没有 → **meme-search**

---

## 注意事项

- **路径限制**：下载路径必须在 `/tmp/openclaw/` 或 `/root/.openclaw/media/` 下，否则 `message` 工具无法读取
- **防盗链**：fabiaoqing 图床有 Referer 校验，下载时必须带 `Referer: https://fabiaoqing.com/`（`--download` 参数已自动处理）
- **网络依赖**：表情包网站偶尔限流（503），多源聚合可自动降级
- **缓存策略**：5分钟 LRU 缓存，重复查询秒回
- **兜底机制**：所有源都不可用时，自动泛化搜索词重试

---

## License

MIT

---

_像搜索引擎一样思考，像狙击手一样精准。🔍🎯_
