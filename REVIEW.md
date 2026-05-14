# meme-search Skill 审查报告

## 一、批量召回测试结果（20个用例）

### 核心指标
| 指标 | 数值 |
|------|------|
| 情感解析准确率 | 75% (15/20) |
| 召回成功率 | 100% (20/20) |
| 平均耗时 | 3.3s/次 |
| 最长耗时 | 10.92s（"气死我了老板又让我改需求"）|

### 情感解析失败案例

| 查询 | 实际 | 期望 | 根因 |
|------|------|------|------|
| "又是周一不想上班" | neutral | tired | 关键词提取为"又是"而非"不想上班" |
| "我真的会谢" | neutral | awkward | 网络热梗，无情感词映射 |
| "绝绝子" | neutral | happy | 网络热梗，无情感词映射 |
| "happy" | neutral | happy | 英文情感词未映射 |
| "sad" | neutral | sad | 英文情感词未映射 |

### Top-1 精确匹配率
- 标题完全包含查询词：85% (17/20)
- 来自 doutula：10次，来自 fabiaoqing：10次（sogou 未被选为 Top-1）

---

## 二、Agent 输入参数分析

### 当前参数设计

```
--query/-q    自然语言查询（推荐）
--keyword/-k  搜索关键词（与 query 二选一）
--emotion/-e  情感标签（英文枚举）
--limit/-l    返回数量上限
--download/-d 下载 Top-1
--output/-o   下载路径
--sources/-s  指定数据源
--json/-j     JSON 输出
--no-cache    禁用缓存
--no-fallback 禁用兜底
```

### 问题

1. **参数冗余**：`--query` 和 `--keyword` 功能重叠，Agent 可能混淆
2. **情感标签语言不一致**：Agent 自然解析出中文情感（"开心"），但参数要求英文（"happy"）
3. **缺少 `--format` 过滤**：无法指定只要 GIF 或不要 GIF
4. **缺少 `--preview`**：无法只获取结果不下载
5. **缺少 `--dry-run`**：无法预览搜索计划而不执行

### 改进建议

```python
# 统一为自然语言查询
python search.py --query "用户原始输入" --limit 5 --json

# 增加 format 过滤
python search.py --query "开心" --format gif --limit 3

# 增加中文情感标签支持（内部自动映射）
python search.py --query "加班累成狗" --emotion "累"  # 内部映射为 tired

# 增加 dry-run 预览搜索计划
python search.py --query "xxx" --dry-run
```

---

## 三、返回结果分析

### 当前返回格式

```json
{
  "success": true,
  "query": "...",
  "results": [{"url", "title", "source", "tags", "score", "format"}],
  "meta": {"parsed", "search_terms", "total_recalled", "after_dedup", "final_count", "from_cache"}
}
```

### 问题

1. **缺少图片元信息**：没有 width/height/file_size，Agent 无法判断图片质量
2. **缺少搜索结果为空时的友好提示**：success=true 但 results=[] 时，Agent 不知道如何处理
3. **没有多样性指标**：Top-3 可能来自同一来源、同一组表情包
4. **没有置信度说明**：score 是绝对值，Agent 不知道 60分算高还是低
5. **缺少下载状态**：如果 `--download` 失败，结果中没有错误信息

### 改进建议

```json
{
  "success": true,
  "query": "...",
  "results": [...],
  "meta": {
    "parsed": {"emotion": "happy", "confidence": 0.85},
    "quality": {
      "best_score": 76.0,
      "score_range": "42-76",
      "confidence_level": "high"
    },
    "diversity": {
      "sources": ["doutula", "fabiaoqing"],
      "unique_titles": 5
    }
  },
  "download_status": {
    "success": true,
    "path": "/tmp/openclaw/memes/meme.jpg",
    "size": 48138,
    "width": 440,
    "height": 489
  }
}
```

---

## 四、Skill-Creator 审查

### 4.1 Skill 结构

| 检查项 | 状态 | 说明 |
|--------|------|------|
| SKILL.md frontmatter | ✅ | name + description + metadata 完整 |
| scripts/ 目录 | ✅ | 脚本可执行 |
| 零外部依赖 | ✅ | 无需 API Key |
| 文档完整性 | ⚠️ | 缺少 CHANGELOG、LICENSE |

### 4.2 Description 触发效果

**当前 description**：
> 多源在线表情包语义搜索技能（策略优化版）。零本地存储，实时抓取主流表情包网站...触发词："表情包"、"斗图"、"发个表情"、"找表情"。

**问题**：
1. 过于被动 — "当用户需要...时触发" 这种表述会让 Agent 倾向于等待用户明确请求
2. 没有与 meme-reply 的区分度 — Agent 可能不清楚何时用本地库、何时用在线搜索
3. 缺少 "pushy" 元素 — skill-creator 建议 description 要更主动

**建议修改**：
```yaml
description: |
  当用户任何消息涉及表情包、斗图、表情、梗图需求时，优先使用此技能进行在线搜索。
  零本地存储，实时抓取发表情网/斗图啦/搜狗表情等数据源，通过语义解析 + 多维评分召回最匹配的表情包。
  与本地 meme-reply 的区别：meme-search 覆盖全网最新热梗，适合特定/最新/本地没有的表情包需求。
  触发场景包括但不限于：用户说"表情包"、"斗图"、"发个表情"、"找表情"、"有没有xxx的表情包"、
  用户要求"在线搜索表情包"、meme-reply 本地匹配不满意时。
  注意：此技能需要网络请求（2-5秒），如用户要求快速响应请优先使用 meme-reply。
```

### 4.3 指令清晰度

| 检查项 | 状态 | 说明 |
|--------|------|------|
| 触发条件 | ⚠️ | 与 meme-reply 的边界模糊 |
| 输入格式 | ✅ | CLI 参数清晰 |
| 输出格式 | ✅ | JSON 结构明确 |
| 错误处理 | ⚠️ | 缺少网络超时的处理说明 |
| 边界情况 | ❌ | 未说明：所有源都不可用怎么办 |

### 4.4 与 meme-reply 的关系

当前问题：两个 skill 可能同时触发，Agent 不知道该用哪个。

建议：
1. 在 meme-search 的 SKILL.md 中增加 "何时不用此技能" 章节
2. 在 meme-reply 的 SKILL.md 中增加 "何时 fallback 到 meme-search" 说明

```markdown
## 何时不用此技能

- 用户没有明确提到表情包/表情/斗图需求 → 不触发
- 用户要求"快点""马上"→ 优先用 meme-reply（本地更快）
- 用户说"随便发个表情"→ 优先用 meme-reply

## 何时从 meme-reply fallback 到此技能

- meme-reply 搜索本地库后没有找到匹配结果
- 用户提到最新的网络热梗（如"绝绝子"、"我真的会谢"）
- 用户明确要求"从网上找"、"在线搜索"
```

### 4.5 测试用例

当前：无测试用例

建议增加 `evals/evals.json`：

```json
{
  "skill_name": "meme-search",
  "evals": [
    {
      "id": 1,
      "prompt": "用户说：'来个开心的表情包'",
      "expected_output": "Agent 应调用 search.py --query '来个开心的表情包' --limit 3 --json",
      "files": []
    },
    {
      "id": 2,
      "prompt": "用户说：'有没有加班累成狗的表情包'",
      "expected_output": "Agent 应解析为 tired 情感，搜索'加班累成狗'",
      "files": []
    },
    {
      "id": 3,
      "prompt": "用户说：'绝绝子'（单独一个词）",
      "expected_output": "Agent 应识别为 happy 情感，搜索'绝绝子'",
      "files": []
    }
  ]
}
```

---

## 五、优先改进清单

### P0（立即修复）
1. **增加英文情感词映射** — happy/sad/angry/confused 等
2. **增加网络热梗映射** — "绝绝子"→happy, "我真的会谢"→awkward
3. **修复关键词提取** — "又是周一不想上班"应提取"不想上班"而非"又是"

### P1（本周内）
4. **优化 description** — 增加触发主动性，明确与 meme-reply 的边界
5. **增加 `--format` 过滤参数**
6. **增加搜索结果为空时的友好返回**
7. **优化 fabiaoqing 限流处理** — 增加指数退避

### P2（未来）
8. **增加图片下载后元信息**（width/height/size）
9. **增加结果多样性指标**
10. **接入更多无 API Key 源** — 百度图片、微博表情
11. **增加用户反馈循环** — 记录点击/发送数据优化排序
