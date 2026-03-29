"""本地情绪分析模型

基于 FinBERT 的中文金融情绪分析
无需调用外部LLM API，支持离线使用
"""
from __future__ import annotations

import os
import re
from typing import Optional, Dict, List
from dataclasses import dataclass

import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification


@dataclass
class SentimentResult:
    """情绪分析结果"""
    score: float  # -1 (negative) to 1 (positive)
    label: str    # 'positive', 'neutral', 'negative'
    confidence: float  # 0-1
    raw_scores: Dict[str, float]  # 原始分数


class LocalSentimentAnalyzer:
    """本地情绪分析器
    
    使用 FinBERT 模型进行中文金融文本情绪分析
    模型会自动下载到本地缓存
    """
    
    # 支持的模型
    MODELS = {
        'finbert-cn': 'yiyanghkust/finbert-tone',  # 中文金融情绪
        'finbert-en': 'ProsusAI/finbert',          # 英文金融情绪
    }
    
    def __init__(
        self,
        model_name: str = 'finbert-cn',
        device: Optional[str] = None,
        max_length: int = 512
    ):
        """
        Args:
            model_name: 模型名称，可选 'finbert-cn', 'finbert-en'
            device: 计算设备，'cuda', 'cpu', 或 None (自动)
            max_length: 最大输入长度
        """
        self.model_name = model_name
        self.model_id = self.MODELS.get(model_name, model_name)
        self.max_length = max_length
        
        # 设置设备
        if device is None:
            self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        else:
            self.device = device
        
        print(f"[Sentiment] Loading model: {self.model_id}")
        print(f"[Sentiment] Device: {self.device}")
        
        # 加载模型和分词器
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.model_id,
                cache_dir='./models_cache'
            )
            self.model = AutoModelForSequenceClassification.from_pretrained(
                self.model_id,
                cache_dir='./models_cache'
            )
            self.model.to(self.device)
            self.model.eval()
            
            # 获取标签映射
            self.labels = self.model.config.id2label
            print(f"[Sentiment] Labels: {self.labels}")
            print(f"[Sentiment] Model loaded successfully")
            
        except Exception as e:
            print(f"[Sentiment] Error loading model: {e}")
            raise
    
    def analyze(self, text: str) -> SentimentResult:
        """分析单条文本的情绪
        
        Args:
            text: 输入文本
            
        Returns:
            SentimentResult: 情绪分析结果
        """
        if not text or not isinstance(text, str):
            return SentimentResult(
                score=0.0,
                label='neutral',
                confidence=0.0,
                raw_scores={}
            )
        
        # 清理文本
        text = self._clean_text(text)
        
        # 分词
        inputs = self.tokenizer(
            text,
            max_length=self.max_length,
            truncation=True,
            padding=True,
            return_tensors='pt'
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        
        # 推理
        with torch.no_grad():
            outputs = self.model(**inputs)
            scores = torch.nn.functional.softmax(outputs.logits, dim=-1)
            scores = scores.cpu().numpy()[0]
        
        # 构建结果
        raw_scores = {self.labels[i]: float(scores[i]) for i in range(len(scores))}
        
        # 获取最高分标签
        max_idx = int(scores.argmax())
        label = self.labels[max_idx]
        confidence = float(scores[max_idx])
        
        # 转换为 -1 到 1 的分数
        score = self._convert_to_sentiment_score(raw_scores)
        
        return SentimentResult(
            score=score,
            label=label,
            confidence=confidence,
            raw_scores=raw_scores
        )
    
    def analyze_batch(self, texts: List[str], batch_size: int = 8) -> List[SentimentResult]:
        """批量分析文本
        
        Args:
            texts: 文本列表
            batch_size: 批大小
            
        Returns:
            List[SentimentResult]: 情绪分析结果列表
        """
        results = []
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batch_results = self._analyze_batch(batch)
            results.extend(batch_results)
        
        return results
    
    def _analyze_batch(self, texts: List[str]) -> List[SentimentResult]:
        """分析一批文本"""
        # 清理文本
        texts = [self._clean_text(t) for t in texts if t]
        
        if not texts:
            return []
        
        # 分词
        inputs = self.tokenizer(
            texts,
            max_length=self.max_length,
            truncation=True,
            padding=True,
            return_tensors='pt'
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        
        # 推理
        with torch.no_grad():
            outputs = self.model(**inputs)
            scores = torch.nn.functional.softmax(outputs.logits, dim=-1)
            scores = scores.cpu().numpy()
        
        # 构建结果
        results = []
        for i, text_scores in enumerate(scores):
            raw_scores = {self.labels[j]: float(text_scores[j]) for j in range(len(self.labels))}
            max_idx = int(text_scores.argmax())
            label = self.labels[max_idx]
            confidence = float(text_scores[max_idx])
            score = self._convert_to_sentiment_score(raw_scores)
            
            results.append(SentimentResult(
                score=score,
                label=label,
                confidence=confidence,
                raw_scores=raw_scores
            ))
        
        return results
    
    def _clean_text(self, text: str) -> str:
        """清理文本"""
        # 移除URL
        text = re.sub(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', '', text)
        # 移除特殊字符
        text = re.sub(r'[^\w\s一-鿿]', ' ', text)
        # 移除多余空格
        text = ' '.join(text.split())
        return text.strip()
    
    def _convert_to_sentiment_score(self, raw_scores: Dict[str, float]) -> float:
        """将原始分数转换为 -1 到 1 的情绪分数
        
        FinBERT通常输出3个类别：
        - positive: 正面情绪
        - neutral: 中性情绪
        - negative: 负面情绪
        
        转换为 -1 到 1 的分数
        """
        # 提取分数
        positive = raw_scores.get('positive', 0.0)
        negative = raw_scores.get('negative', 0.0)
        neutral = raw_scores.get('neutral', 0.0)
        
        # 计算情绪分数
        # 方法：positive - negative，然后用 neutral 平衡
        score = positive - negative
        
        # 归一化到 -1 到 1
        if abs(score) > 0:
            score = score / (positive + negative + neutral)
        
        return float(score)
    
    def get_model_info(self) -> Dict:
        """获取模型信息"""
        return {
            'model_name': self.model_name,
            'model_id': self.model_id,
            'device': self.device,
            'labels': self.labels,
            'max_length': self.max_length,
        }


# 便捷函数
_analyzer_instance: Optional[LocalSentimentAnalyzer] = None


def get_local_analyzer() -> LocalSentimentAnalyzer:
    """获取本地情绪分析器单例"""
    global _analyzer_instance
    if _analyzer_instance is None:
        _analyzer_instance = LocalSentimentAnalyzer()
    return _analyzer_instance


def analyze_sentiment_local(text: str) -> SentimentResult:
    """便捷函数：分析文本情绪"""
    analyzer = get_local_analyzer()
    return analyzer.analyze(text)


if __name__ == "__main__":
    # 测试
    print("Testing Local Sentiment Analyzer...")
    
    try:
        analyzer = LocalSentimentAnalyzer()
        
        # 测试文本
        test_texts = [
            "沪深300指数大涨，市场情绪乐观",
            "股市暴跌，投资者恐慌性抛售",
            "市场横盘震荡，观望情绪浓厚",
        ]
        
        print("\n单条分析测试:")
        for text in test_texts:
            result = analyzer.analyze(text)
            print(f"\n文本: {text}")
            print(f"  分数: {result.score:+.3f}")
            print(f"  标签: {result.label}")
            print(f"  置信度: {result.confidence:.3f}")
        
        print("\n批量分析测试:")
        results = analyzer.analyze_batch(test_texts)
        for text, result in zip(test_texts, results):
            print(f"{text[:20]}... -> {result.score:+.3f} ({result.label})")
        
        print("\n模型信息:")
        info = analyzer.get_model_info()
        for k, v in info.items():
            print(f"  {k}: {v}")
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
