"""
通用工具函数 - 表情包搜索 skill
"""

import hashlib
import re
import time
from typing import List, Dict, Any
import random

# 用户情感 → 搜索关键词扩展映射
EMOTION_KEYWORDS = {
    "开心": ["开心", "高兴", "快乐", "哈哈", "笑死", "乐了", "嘻嘻", "耶"],
    "难过": ["难过", "伤心", "哭", "泪目", "emo", "扎心", "悲伤", "委屈"],
    "生气": ["生气", "愤怒", "恼火", "气死", "暴躁", "炸毛", "火大", "滚"],
    "无语": ["无语", "无奈", "翻白眼", "呵呵", "拜托", "服了", "离谱", "emmm"],
    "惊讶": ["惊讶", "震惊", "卧槽", "wtf", "天啊", "不可思议", "omg"],
    "害怕": ["害怕", "恐惧", "怂", "瑟瑟发抖", "惊吓", "恐怖", "慌"],
    "疑惑": ["疑惑", "问号", "不解", "懵逼", "啥", "wtf", "黑人问号"],
    "疲惫": ["疲惫", "累", "躺平", "困", "哈欠", "社畜", "瘫", "倦"],
    "撒娇": ["撒娇", "可爱", "卖萌", "求求", "拜托", "委屈巴巴", "嘤嘤嘤"],
    "嘲讽": ["嘲讽", "讽刺", "阴阳怪气", "冷笑", "呵呵", "就你", "得了吧"],
    "鼓励": ["加油", "冲", "你可以", "棒棒", "赞", "牛", "厉害", "respect"],
    "尴尬": ["尴尬", "社死", "脚趾抠地", "汗颜", "捂脸", "呃", "哈"],
    "得意": ["得意", "骄傲", "嘚瑟", "赢麻", "起飞", "横着走", "嚣张"],
    "温柔": ["温柔", "抱抱", "摸摸", "乖", "心疼", "暖", "爱你", "贴贴"],
    "吃瓜": ["吃瓜", "看戏", "围观", "前排", "八卦", "666", "刺激"],
}

# 同义词扩展（用于搜索词生成）
SYNONYMS = {
    "狗": ["狗狗", "修勾", "狗子", "汪星人"],
    "猫": ["猫咪", "喵", "猫猫", "小猫咪"],
    "老板": ["领导", "上司", "主管", "甲方", "资本"],
    "打工人": ["社畜", "牛马", "搬砖", "码农", "职场"],
    "钱": ["暴富", "穷", "工资", "赚钱", "财富自由"],
    "恋爱": ["脱单", "狗粮", "情侣", "暧昧", "crush"],
    "加班": ["996", "通宵", "熬夜", "肝", "赶ddl"],
    "减肥": ["健身", "瘦", "自律", "管住嘴", "热量"],
}


def normalize_text(text: str) -> str:
    """标准化文本：去空白、转小写"""
    return text.strip().lower()


def extract_pure_keywords(text: str) -> List[str]:
    """从文本中提取纯关键词（去除语气词、标点）"""
    # 去除标点、特殊字符
    cleaned = re.sub(r'[^\w\u4e00-\u9fff\s]', ' ', text)
    # 去除常见语气词
    stopwords = {"的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好", "自己", "这"}
    words = [w.strip() for w in cleaned.split() if len(w.strip()) > 0]
    return [w for w in words if w not in stopwords and len(w) >= 2]


def expand_keywords(keywords: List[str]) -> List[str]:
    """扩展关键词（同义词替换）"""
    expanded = set(keywords)
    for kw in keywords:
        for key, syns in SYNONYMS.items():
            if key in kw or kw in key:
                expanded.update(syns)
    return list(expanded)


def emotion_to_keywords(emotion: str) -> List[str]:
    """将情感标签转换为搜索关键词列表"""
    emotion = emotion.strip()
    for key, words in EMOTION_KEYWORDS.items():
        if key == emotion or key in emotion:
            return words
    return [emotion]


def dedup_results(results: List[Dict[str, Any]], key: str = "url") -> List[Dict[str, Any]]:
    """按指定键去重，保留第一个"""
    seen = set()
    unique = []
    for r in results:
        val = r.get(key, "")
        if val and val not in seen:
            seen.add(val)
            unique.append(r)
    return unique


# 无效 URL 模式（占位图、错误图、追踪像素等）
INVALID_URL_PATTERNS = [
    "gif.png",  # 常见占位图
    "pixel",
    "1x1",
    "blank",
    "spacer",
    "tracking",
    "analytics",
]


def is_valid_image_url(url: str) -> bool:
    """检查 URL 是否为有效的表情包图片链接"""
    if not url or not url.startswith("http"):
        return False
    url_lower = url.lower()
    # 排除已知的无效模式
    for pattern in INVALID_URL_PATTERNS:
        if pattern in url_lower:
            return False
    return True


def score_result(result: Dict[str, Any], query_emotion: str, query_keywords: List[str]) -> float:
    """
    简单的相关性评分函数
    基于：标题匹配度、情感匹配度、来源质量
    """
    score = 0.0
    title = result.get("title", "")
    tags = result.get("tags", [])
    source = result.get("source", "")
    url = result.get("url", "")
    
    # 0. URL 有效性惩罚
    if not is_valid_image_url(url):
        score -= 100  # 直接淘汰
        return score
    
    # 1. 标题关键词匹配（0-40分）
    title_lower = title.lower()
    # 支持空格分隔的多个关键词
    all_keywords = []
    for kw in query_keywords:
        all_keywords.extend(kw.split())
    all_keywords = list(set(all_keywords))
    
    for kw in all_keywords:
        if len(kw) < 2:
            continue
        if kw.lower() in title_lower:
            score += 10
            
    # 2. 标签匹配（0-30分）
    for tag in tags:
        tag_lower = tag.lower()
        for kw in all_keywords:
            if len(kw) < 2:
                continue
            if kw.lower() in tag_lower or tag_lower in kw.lower():
                score += 5
                
    # 3. 情感匹配（0-20分）
    emotion_words = emotion_to_keywords(query_emotion)
    for ew in emotion_words:
        if ew.lower() in title_lower:
            score += 8
            
    # 4. 来源质量加成（0-10分）
    source_scores = {
        "fabiaoqing": 8,
        "sogou": 6,
    }
    score += source_scores.get(source, 5)
    
    return score


def url_to_id(url: str) -> str:
    """URL 转唯一 ID"""
    return hashlib.md5(url.encode()).hexdigest()[:12]


class RateLimiter:
    """简单速率限制器"""
    def __init__(self, min_interval: float = 0.5):
        self.min_interval = min_interval
        self.last_request = 0
        
    def wait(self):
        """等待到可以发送下一个请求"""
        now = time.time()
        elapsed = now - self.last_request
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self.last_request = time.time()


# 全局 limiter 实例
limiter = RateLimiter(min_interval=0.3)


def get_random_user_agent() -> str:
    """随机 User-Agent"""
    agents = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    ]
    return random.choice(agents)
