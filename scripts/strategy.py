"""
搜索策略引擎 - 表情包语义搜索的核心策略层

负责：
1. 查询解析与关键词提取
2. 搜索词扩展与生成
3. 结果评分与排序
4. 缓存管理
5. 兜底策略
"""

import re
import time
import hashlib
from typing import List, Dict, Any, Optional, Tuple
from collections import OrderedDict


# ============================================================
# 1. 查询解析
# ============================================================

# 情感 → 关键词映射（用于排序加权）
EMOTION_KEYWORDS = {
    "happy": ["开心", "高兴", "快乐", "哈哈", "笑", "棒", "赞", "耶", "好", "不错", "爽", "给力"],
    "sad": ["难过", "伤心", "哭", "泪", "emo", "扎心", "悲伤", "委屈", "痛苦", "失望"],
    "angry": ["生气", "愤怒", "恼火", "气", "暴躁", "炸", "火大", "滚", "烦", "讨厌"],
    "confused": ["无语", "无奈", "疑惑", "问号", "懵逼", "不解", "什么", "呃"],
    "surprised": ["惊讶", "震惊", "卧槽", "天啊", "不可思议", "omg", "哇"],
    "tired": ["累", "疲惫", "困", "躺平", "瘫", "倦", "撑不住", "加班", "熬夜", "通宵"],
    "love": ["爱", "喜欢", "心动", "抱抱", "贴贴", "么么", "撒娇", "可爱"],
    "sarcastic": ["嘲讽", "讽刺", "阴阳", "冷笑", "呵呵", "得了吧", "装", "演",
                   "啊对对对", "你厉害", "给你一个大拇哥", "典", "急", "孝"],
    "awkward": ["尴尬", "社死", "汗颜", "捂脸", "脚趾", "呃", "哈",
                "我真的会谢", "栓q", "无语子", "就离谱", "蚌埠住了", "破防"],
    "neutral": [],
    # 英文情感词直接合并到对应情感
    "happy": ["开心", "高兴", "快乐", "哈哈", "笑", "棒", "赞", "耶", "好", "不错", "爽", "给力",
              "happy", "joy", "excited", "cheerful", "delighted", "glad", "pleased",
              "绝绝子", "yyds", "666", "芜湖", "起飞", "赢麻"],
    "sad": ["难过", "伤心", "哭", "泪", "emo", "扎心", "悲伤", "委屈", "痛苦", "失望",
            "sad", "upset", "depressed", "unhappy", "miserable", "gloomy", "heartbroken"],
    "angry": ["生气", "愤怒", "恼火", "气", "暴躁", "炸", "火大", "滚", "烦", "讨厌",
              "angry", "mad", "furious", "irritated", "annoyed", "rage", "pissed"],
    "confused": ["无语", "无奈", "疑惑", "问号", "懵逼", "不解", "什么", "呃",
                 "confused", "puzzled", "bewildered", "perplexed", "baffled"],
    "surprised": ["惊讶", "震惊", "卧槽", "天啊", "不可思议", "omg", "哇",
                  "surprised", "shocked", "amazed", "astonished", "stunned", "wow"],
    "tired": ["累", "疲惫", "困", "躺平", "瘫", "倦", "撑不住", "加班", "熬夜", "通宵",
              "不想上班", "周一", "不想工作", "打工人", "搬砖",
              "tired", "exhausted", "sleepy", "weary", "fatigued", "drained"],
    "love": ["爱", "喜欢", "心动", "抱抱", "贴贴", "么么", "撒娇", "可爱",
             "love", "adore", "cherish", "affection", "crush"],
}

# 停用词
STOPWORDS = {
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个", "上", "也", "很",
    "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好", "自己", "这", "那", "他", "她", "它",
    "们", "个", "吗", "呢", "吧", "啊", "哦", "嗯", "哈", "唉", "喂", "嘛", "呗",
}

# 常见热梗/场景词库（用于搜索扩展）
TRENDING_SCENES = {
    "加班": ["996", "社畜", "牛马", "肝", "熬夜", "通宵", "deadline"],
    "开心": ["哈哈", "笑死", "乐", "耶", "起飞", "赢麻"],
    "难过": ["emo", "泪目", "扎心", "破防", "玉玉"],
    "生气": ["暴躁", "火大", "炸毛", " rage"],
    "吃瓜": ["围观", "看戏", "前排", "刺激", "666"],
    "恋爱": ["脱单", "狗粮", "crush", "暧昧", "分手"],
    "工作": ["职场", "老板", "甲方", "工资", "摸鱼"],
    "学习": ["考试", "挂科", "ddl", "论文", "复习"],
}

# 同义词扩展
SYNONYMS = {
    "狗": ["狗狗", "修勾", "狗子", "汪星人"],
    "猫": ["猫咪", "喵", "猫猫", "小猫咪"],
    "老板": ["领导", "上司", "主管", "甲方", "资本"],
    "打工人": ["社畜", "牛马", "搬砖", "码农", "职场"],
    "钱": ["暴富", "穷", "工资", "赚钱", "财富自由"],
    "加班": ["996", "通宵", "熬夜", "肝", "赶ddl"],
}


class QueryParser:
    """查询解析器"""
    
    @staticmethod
    def detect_emotion(text: str) -> str:
        """检测文本情感标签"""
        text_lower = text.lower()
        best_emotion = "neutral"
        max_matches = 0
        
        for emotion, keywords in EMOTION_KEYWORDS.items():
            if emotion == "neutral":
                continue
            matches = sum(1 for kw in keywords if kw in text_lower)
            if matches > max_matches:
                max_matches = matches
                best_emotion = emotion
        
        return best_emotion
    
    @staticmethod
    def extract_keywords(text: str, max_keywords: int = 3) -> List[str]:
        """
        提取核心搜索关键词
        
        策略：
        1. 短查询（2-8字）直接保留原句
        2. 长查询优先提取2-4字的短词组（核心意图通常更短）
        3. 避免贪婪匹配导致长无意义词组优先
        """
        text = text.strip()
        if not text:
            return []
        
        # 短查询直接保留
        if 2 <= len(text) <= 8:
            return [text]
        
        # 清理文本
        cleaned = re.sub(r'[^\w\u4e00-\u9fff\s]', ' ', text)
        
        # 构建优先级词库（情感词 + 场景词 + 常见场景词）
        priority_words = set()
        for emotion_kws in EMOTION_KEYWORDS.values():
            priority_words.update(emotion_kws)
        for scene_kws in TRENDING_SCENES.values():
            priority_words.update(scene_kws)
        # 补充常见场景词
        priority_words.update({"上班", "下班", "睡觉", "吃饭", "游戏", "手机", "电脑"})
        
        def priority_score(phrase: str) -> int:
            score = 0
            # 包含优先级词加分（权重最高）
            for pw in priority_words:
                if pw in phrase:
                    score += 5
            # 长度适中（2-4字）加分——短词组通常更精准
            if 2 <= len(phrase) <= 4:
                score += 2
            elif 5 <= len(phrase) <= 6:
                score += 1
            return score
        
        # 提取候选词组：先提取2-4字短词组，再提取5-6字
        # 这样能避免贪婪匹配导致"又是周一不想"覆盖"不想上班"
        short_phrases = re.findall(r'[\u4e00-\u9fff]{2,4}', cleaned)
        long_phrases = re.findall(r'[\u4e00-\u9fff]{5,6}', cleaned)
        
        # 合并，短词组优先（因为它们更可能是核心意图）
        all_phrases = short_phrases + long_phrases
        
        # 去重并按优先级排序
        seen = set()
        unique = []
        for w in all_phrases:
            if w not in seen and w not in STOPWORDS and len(w) >= 2:
                seen.add(w)
                unique.append(w)
        
        unique.sort(key=priority_score, reverse=True)
        
        # 返回前 N 个
        if unique:
            return unique[:max_keywords]
        
        # 回退：保留原查询前8个字
        fallback = cleaned.strip().replace(' ', '')[:8]
        if len(fallback) >= 2:
            return [fallback]
        
        return []
    
    @staticmethod
    def expand_search_keywords(keywords: List[str], emotion: str) -> List[Tuple[str, float]]:
        """
        扩展搜索关键词，返回 (关键词, 权重) 列表
        权重越高，优先级越高
        
        策略（保守扩展，避免召回泛滥）：
        1. 原词权重最高（1.0）
        2. 核心单字组合次之（0.8）
        3. 同义词扩展再次（0.6）—— 限制最多2个
        4. 情感相关词作为补充（0.5）—— 限制最多2个
        5. 场景扩展（0.5）—— 限制最多2个
        
        总扩展词不超过 6 个，避免过度召回
        """
        expanded = []
        
        # 1. 原词（最高权重）
        for kw in keywords:
            expanded.append((kw, 1.0))
        
        # 2. 如果是多字词，尝试拆分核心字（针对中文）
        for kw in keywords:
            if len(kw) >= 4:
                # 取前2个字作为简化搜索词
                short = kw[:2]
                if short not in [e[0] for e in expanded]:
                    expanded.append((short, 0.8))
        
        # 3. 同义词扩展（最多2个）
        # 注意：只在原词与 SYNONYMS 的 key 完全匹配或高度匹配时才扩展
        # 避免字面匹配（如"累成狗"中的"狗"）导致无关扩展
        synonym_count = 0
        for kw in keywords:
            for key, syns in SYNONYMS.items():
                # 严格匹配：原词包含 key，且 key 是原词的核心部分（不是边缘字）
                if key in kw:
                    # 只有当 key 在词中位置合理时才扩展
                    # 例如"累成狗"中的"狗"是最后一个字，不应扩展"狗狗"
                    # "狗狗"本身才应扩展
                    idx = kw.find(key)
                    # key 应在词的开头或作为独立词组
                    if idx == 0 or (idx > 0 and len(key) >= 2):
                        for syn in syns[:1]:  # 更保守：每个词最多扩展1个
                            if syn not in [e[0] for e in expanded]:
                                expanded.append((syn, 0.6))
                                synonym_count += 1
                                if synonym_count >= 2:
                                    break
                if synonym_count >= 2:
                    break
        
        # 4. 场景/热梗扩展（最多2个）
        scene_count = 0
        for kw in keywords:
            for scene, related in TRENDING_SCENES.items():
                if scene in kw or kw in scene:
                    for rel in related[:2]:
                        if rel not in [e[0] for e in expanded]:
                            expanded.append((rel, 0.5))
                            scene_count += 1
                            if scene_count >= 2:
                                break
                if scene_count >= 2:
                    break
        
        # 5. 情感词扩展（当关键词太少时，最多2个）
        if len(keywords) <= 1 and emotion != "neutral":
            emotion_words = EMOTION_KEYWORDS.get(emotion, [])[:2]
            for ew in emotion_words:
                if ew not in [e[0] for e in expanded]:
                    expanded.append((ew, 0.5))
        
        return expanded
    
    # 热门/套图触发词
    TRENDING_TRIGGERS = ["热门", "hot", "trending", "火爆", "最火的", "最近火的"]
    HOT_SETS_TRIGGERS = ["套图", "一组", "表情包组", "套装", "系列", "合集", "大全"]

    @classmethod
    def parse(cls, query: str) -> Dict[str, Any]:
        """
        完整解析查询
        返回: {"emotion": str, "keywords": [str], "search_terms": [(str, float)], "scene": str, "recall_mode": str}
        """
        query_lower = query.lower().strip()

        # 检测召回模式
        recall_mode = "search"
        if any(t in query_lower for t in [t.lower() for t in cls.TRENDING_TRIGGERS]):
            recall_mode = "trending"
        elif any(t in query_lower for t in [t.lower() for t in cls.HOT_SETS_TRIGGERS]):
            recall_mode = "hot_sets"

        emotion = cls.detect_emotion(query)
        keywords = cls.extract_keywords(query)
        search_terms = cls.expand_search_keywords(keywords, emotion)

        return {
            "emotion": emotion,
            "keywords": keywords,
            "search_terms": search_terms,
            "scene": query.strip()[:50],
            "recall_mode": recall_mode,
        }


# ============================================================
# 2. 评分引擎
# ============================================================

# 无效 URL 模式
INVALID_URL_PATTERNS = ["gif.png", "pixel", "1x1", "blank", "spacer", "tracking", "analytics"]

# 来源质量分
SOURCE_QUALITY = {
    "fabiaoqing": 0.9,
    "sogou": 0.75,
}


class ScoringEngine:
    """结果评分引擎"""
    
    @staticmethod
    def is_valid_url(url: str) -> bool:
        """URL 有效性检查"""
        if not url or not url.startswith("http"):
            return False
        url_lower = url.lower()
        for pattern in INVALID_URL_PATTERNS:
            if pattern in url_lower:
                return False
        return True
    
    @classmethod
    def score(cls, result: Dict[str, Any], query: Dict[str, Any]) -> float:
        """
        综合评分
        
        维度：
        1. 相关性分 (0-40): 标题/标签与搜索词的匹配度
        2. 情感分 (0-20): 与查询情感的匹配度
        3. 来源质量分 (0-10): 数据源的可靠性
        4. 时效分 (0-15): 图片的新鲜度（通过URL特征推断）
        5. 质量分 (0-15): 图片质量（通过URL/标题推断清晰度、大小）
        
        总分: 0-100
        """
        url = result.get("url", "")
        title = result.get("title", "")
        tags = result.get("tags", [])
        source = result.get("source", "")
        
        # 0. 基础过滤
        if not cls.is_valid_url(url):
            return -999  # 无效结果直接淘汰
        
        score = 0.0
        title_lower = title.lower()
        
        # 1. 相关性分 (0-40)
        relevance = 0
        search_terms = query.get("search_terms", [])
        for term, weight in search_terms:
            term_lower = term.lower()
            # 标题精确匹配（权重高）
            if term_lower in title_lower:
                relevance += 12 * weight
            # 标签匹配
            for tag in tags:
                if term_lower in tag.lower():
                    relevance += 6 * weight
            # URL 中包含关键词（通常是文件路径）
            if term_lower in url.lower():
                relevance += 3 * weight
        relevance = min(relevance, 40)
        score += relevance
        
        # 2. 情感分 (0-20)
        emotion = query.get("emotion", "neutral")
        emotion_score = 0
        if emotion != "neutral":
            emotion_words = EMOTION_KEYWORDS.get(emotion, [])
            for ew in emotion_words:
                if ew.lower() in title_lower:
                    emotion_score += 4
                for tag in tags:
                    if ew.lower() in tag.lower():
                        emotion_score += 2
            emotion_score = min(emotion_score, 20)
        score += emotion_score
        
        # 3. 来源质量分 (0-10)
        source_score = SOURCE_QUALITY.get(source, 0.5) * 10
        score += source_score
        
        # 4. 时效分 (0-15)
        # 通过 URL 特征推断时效性
        freshness = cls._calculate_freshness(url, title)
        score += freshness
        
        # 5. 质量分 (0-15)
        quality = cls._calculate_quality(url, title, result)
        score += quality
        
        return round(score, 2)
    
    @staticmethod
    def _calculate_freshness(url: str, title: str) -> float:
        """
        时效性评分 (0-15)
        推断图片的新旧程度：
        - URL 中包含日期格式（如 2024/05/）→ 高分
        - 标题中包含热梗词 → 较高分
        - 文件名随机/无日期 → 中等分
        """
        score = 5.0  # 基础分
        url_lower = url.lower()
        title_lower = title.lower()
        
        # 检查 URL 中是否有日期特征
        # 常见格式: 2024, 202405, 2024/05, 2024-05
        year_month_patterns = [
            r'202[4-9]',  # 2024-2029 年
            r'202[4-9][0-1][0-9]',  # 年月
        ]
        for pattern in year_month_patterns:
            if re.search(pattern, url):
                score += 5
                break
        
        # 标题包含热梗词 → 较新
        trending_words = ["热梗", "新梗", "最新", "2024", "2025", "2026"]
        for tw in trending_words:
            if tw in title_lower:
                score += 3
                break
        
        # 文件名不是纯随机（有一定规律）→ 可能来自规范化的图床
        # 这通常意味着更稳定的来源
        filename = url.split('/')[-1]
        if len(filename) > 20 and any(c.isdigit() for c in filename):
            score += 2
        
        return min(score, 15)
    
    @staticmethod
    def _calculate_quality(url: str, title: str, result: Dict[str, Any]) -> float:
        """
        质量评分 (0-15)
        推断图片的视觉质量：
        - 大尺寸图片 → 高分
        - GIF 格式（表情包常见）→ 加分
        - URL 路径暗示原图/大图 → 加分
        - 标题包含质量描述 → 加分
        """
        score = 3.0  # 降低基础分，让相关性分更主导
        url_lower = url.lower()
        
        # 格式加分
        fmt = result.get("format", "").lower()
        if fmt == "gif":
            score += 2.5  # GIF 是表情包的黄金格式
        elif fmt in ["jpg", "jpeg", "png"]:
            score += 1.5
        elif fmt == "webp":
            score += 1
        
        # URL 中包含尺寸暗示
        size_hints = ["large", "big", "original", "bmiddle", "mw"]
        for hint in size_hints:
            if hint in url_lower:
                score += 1
                break
        
        # 标题中包含质量描述
        quality_words = ["高清", "大图", "原图", "清晰", "高质量"]
        for qw in quality_words:
            if qw in title.lower():
                score += 1
                break
        
        # 文件名长度（过短可能是缩略图）
        filename = url.split('/')[-1]
        if len(filename) < 15:
            score -= 1  # 可能是缩略图
        
        return min(max(score, 0), 15)


# ============================================================
# 3. 缓存管理
# ============================================================

class LRUCache:
    """LRU 缓存（内存级）"""
    
    def __init__(self, max_size: int = 50, ttl_seconds: int = 300):
        self.max_size = max_size
        self.ttl = ttl_seconds
        self._cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
    
    def _make_key(self, query: str, emotion: str, sources: str) -> str:
        """生成缓存 key"""
        raw = f"{query}|{emotion}|{sources}"
        return hashlib.md5(raw.encode()).hexdigest()
    
    def get(self, query: str, emotion: str = "", sources: str = "") -> Optional[List[Dict[str, Any]]]:
        """获取缓存结果"""
        key = self._make_key(query, emotion, sources)
        if key not in self._cache:
            return None
        
        entry = self._cache[key]
        # 检查是否过期
        if time.time() - entry["timestamp"] > self.ttl:
            del self._cache[key]
            return None
        
        # 移动到末尾（最近使用）
        self._cache.move_to_end(key)
        return entry["results"]
    
    def set(self, query: str, emotion: str, sources: str, results: List[Dict[str, Any]]):
        """设置缓存"""
        key = self._make_key(query, emotion, sources)
        
        # 如果满了，移除最旧的
        if len(self._cache) >= self.max_size and key not in self._cache:
            self._cache.popitem(last=False)
        
        self._cache[key] = {
            "results": results,
            "timestamp": time.time(),
        }
        self._cache.move_to_end(key)
    
    def clear(self):
        """清空缓存"""
        self._cache.clear()
    
    def stats(self) -> Dict[str, Any]:
        """缓存统计"""
        now = time.time()
        valid = sum(1 for v in self._cache.values() if now - v["timestamp"] <= self.ttl)
        return {
            "total": len(self._cache),
            "valid": valid,
            "expired": len(self._cache) - valid,
            "max_size": self.max_size,
            "ttl": self.ttl,
        }


# ============================================================
# 4. 兜底策略
# ============================================================

class FallbackStrategy:
    """兜底策略：当搜索结果为空或太少时的补救措施"""
    
    # 通用表情包兜底词（保证任何情况都能搜到结果）
    FALLBACK_TERMS = [
        "搞笑", "热门", "经典", "表情包", "斗图",
    ]
    
    @classmethod
    def get_fallback_query(cls, original_query: str, emotion: str) -> str:
        """
        生成兜底搜索词
        策略：
        1. 如果原查询太短（<2字），用通用词
        2. 如果原查询是情感词，用情感+通用词组合
        3. 否则用原查询的核心字 + 通用词
        """
        original = original_query.strip()
        
        if len(original) < 2:
            return "搞笑表情包"
        
        if emotion != "neutral":
            emotion_cn = {
                "happy": "开心", "sad": "难过", "angry": "生气",
                "confused": "无语", "surprised": "惊讶", "tired": "累",
                "love": "喜欢", "sarcastic": "嘲讽", "awkward": "尴尬",
            }.get(emotion, "搞笑")
            return f"{emotion_cn}表情包"
        
        # 取前两个字 + 表情包
        core = original[:2] if len(original) >= 2 else original
        return f"{core}表情包"
    
    @classmethod
    def should_fallback(cls, results: List[Dict[str, Any]], min_results: int = 3) -> bool:
        """判断是否需要触发兜底"""
        return len(results) < min_results


# ============================================================
# 5. 主搜索策略接口
# ============================================================

class SearchStrategy:
    """搜索策略主类"""
    
    def __init__(self, cache_size: int = 50, cache_ttl: int = 300):
        self.parser = QueryParser()
        self.scorer = ScoringEngine()
        self.cache = LRUCache(max_size=cache_size, ttl_seconds=cache_ttl)
        self.fallback = FallbackStrategy()
    
    def parse(self, query: str) -> Dict[str, Any]:
        """解析查询"""
        return self.parser.parse(query)
    
    def score_results(self, results: List[Dict[str, Any]], query_parsed: Dict[str, Any]) -> List[Dict[str, Any]]:
        """对结果评分并排序"""
        scored = []
        for r in results:
            s = self.scorer.score(r, query_parsed)
            if s > 0:  # 只保留有效结果
                r["score"] = s
                scored.append(r)
        
        # 按分数降序
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored
    
    def get_search_terms(self, query_parsed: Dict[str, Any]) -> List[Tuple[str, float]]:
        """获取搜索词列表（带权重）"""
        return query_parsed.get("search_terms", [])
    
    def check_cache(self, query: str, emotion: str, sources: str) -> Optional[List[Dict[str, Any]]]:
        """检查缓存"""
        return self.cache.get(query, emotion, sources)
    
    def save_cache(self, query: str, emotion: str, sources: str, results: List[Dict[str, Any]]):
        """保存到缓存"""
        self.cache.set(query, emotion, sources, results)
    
    def should_fallback(self, results: List[Dict[str, Any]], min_results: int = 3) -> bool:
        """判断是否需要兜底"""
        return self.fallback.should_fallback(results, min_results)
    
    def get_fallback_query(self, query_parsed: Dict[str, Any]) -> str:
        """获取兜底搜索词"""
        scene = query_parsed.get("scene", "")
        emotion = query_parsed.get("emotion", "neutral")
        return self.fallback.get_fallback_query(scene, emotion)
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        return self.cache.stats()
