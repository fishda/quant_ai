"""LSTM信号生成引擎

提供基于LSTM神经网络的时序预测和交易信号生成功能。

核心功能：
- LSTM模型训练和预测
- 特征工程（SMA、RSI、MACD等）
- 信号生成和置信度计算
- 模型版本管理
"""

from __future__ import annotations

import os
import pickle
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler

# 可选导入，运行时检查
try:
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False


class FeatureEngine:
    """特征工程引擎

    计算各种技术指标作为LSTM模型的输入特征。
    """

    def __init__(self):
        """初始化特征引擎"""
        pass

    def compute_sma(self, prices: pd.Series, window: int) -> pd.Series:
        """计算简单移动平均

        Args:
            prices: 价格序列
            window: 窗口大小

        Returns:
            SMA序列
        """
        return prices.rolling(window=window, min_periods=1).mean()

    def compute_rsi(self, prices: pd.Series, window: int = 14) -> pd.Series:
        """计算相对强弱指标RSI

        Args:
            prices: 价格序列
            window: RSI窗口大小（默认14）

        Returns:
            RSI序列 [0, 100]
        """
        delta = prices.diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)

        avg_gain = gain.rolling(window=window, min_periods=1).mean()
        avg_loss = loss.rolling(window=window, min_periods=1).mean()

        rs = avg_gain / (avg_loss + 1e-10)
        rsi = 100 - (100 / (1 + rs))

        # 归一化到 [0, 1]
        return (rsi / 100).clip(0, 1)

    def compute_macd(self, prices: pd.Series) -> pd.Series:
        """计算MACD指标

        Args:
            prices: 价格序列

        Returns:
            MACD序列
        """
        ema_12 = prices.ewm(span=12, adjust=False).mean()
        ema_26 = prices.ewm(span=26, adjust=False).mean()
        macd = ema_12 - ema_26
        return macd

    def compute_volatility(self, prices: pd.Series, window: int = 20) -> pd.Series:
        """计算波动率（滚动标准差）

        Args:
            prices: 价格序列
            window: 窗口大小

        Returns:
            波动率序列
        """
        returns = prices.pct_change()
        return returns.rolling(window=window, min_periods=1).std() * np.sqrt(252)

    def compute_return(self, prices: pd.Series, periods: int = 1) -> pd.Series:
        """计算收益率

        Args:
            prices: 价格序列
            periods: 期数

        Returns:
            收益率序列
        """
        return prices.pct_change(periods=periods)

    def engineer_all(self, df: pd.DataFrame) -> pd.DataFrame:
        """计算所有特征

        Args:
            df: 原始OHLCV数据

        Returns:
            包含所有特征的DataFrame
        """
        close = df['Close']

        features = pd.DataFrame(index=df.index)
        features['close'] = close
        features['volume'] = df['Volume']

        # SMA特征
        features['sma_5'] = self.compute_sma(close, 5)
        features['sma_10'] = self.compute_sma(close, 10)
        features['sma_20'] = self.compute_sma(close, 20)

        # RSI特征
        features['rsi_6'] = self.compute_rsi(close, 6)
        features['rsi_12'] = self.compute_rsi(close, 12)

        # MACD特征
        features['macd'] = self.compute_macd(close)

        # 波动率特征
        features['volatility'] = self.compute_volatility(close, 20)

        # 收益率特征
        features['return_1d'] = self.compute_return(close, 1)
        features['return_5d'] = self.compute_return(close, 5)

        # 价格与均线的偏离度
        features['deviation_sma5'] = (close - features['sma_5']) / features['sma_5']
        features['deviation_sma10'] = (close - features['sma_10']) / features['sma_10']
        features['deviation_sma20'] = (close - features['sma_20']) / features['sma_20']

        # 成交量变化
        features['volume_change'] = features['volume'].pct_change()

        # 掉期 Dynamically create future target for supervised learning
        features['target'] = close.pct_change(periods=-1).shift(-1)

        return features


class LSTMModel:
    """LSTM神经网络模型

    用于时序数据预测和信号生成。
    """

    TF_AVAILABLE = False

    @classmethod
    def check_tf_available(cls) -> bool:
        """检查TensorFlow是否可用"""
        try:
            import tensorflow as tf
            return True
        except ImportError:
            return False

    def __init__(self,
                 sequence_length: int = 20,
                 hidden_size: int = 64,
                 num_layers: int = 2,
                 dropout: float = 0.2,
                 learning_rate: float = 0.001,
                 model_dir: str = "models/lstm"):
        """初始化LSTM模型

        Args:
            sequence_length: 输入序列长度
            hidden_size: 隐藏层维度
            num_layers: LSTM层数
            dropout: Dropout比例
            learning_rate: 学习率
            model_dir: 模型保存目录
        """
        self.sequence_length = sequence_length
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout
        self.learning_rate = learning_rate
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)

        self.model: Optional[keras.Model] = None
        self.scaler: Optional[MinMaxScaler] = None
        self.feature_columns: List[str] = []
        self.is_built = False

        # 检查TensorFlow
        if not LSTMModel.TF_AVAILABLE:
            LSTMModel.TF_AVAILABLE = self.check_tf_available()

    def build_model(self,
                    input_dim: int,
                    output_dim: int = 1) -> keras.Model:
        """构建LSTM模型结构

        Args:
            input_dim: 输入特征维度
            output_dim: 输出维度

        Returns:
            编译后的Keras模型
        """
        if not self.TF_AVAILABLE:
            raise ImportError("TensorFlow未安装。请运行: pip install tensorflow")

        model = keras.Sequential([
            layers.Input(shape=(self.sequence_length, input_dim)),

            # LSTM层 1
            layers.LSTM(self.hidden_size, return_sequences=True),
            layers.Dropout(self.dropout),

            # LSTM层 2
            layers.LSTM(self.hidden_size, return_sequences=False),
            layers.Dropout(self.dropout),

            # 全连接层
            layers.Dense(self.hidden_size // 2, activation='relu'),
            layers.Dropout(self.dropout / 2),

            # 输出层
            layers.Dense(output_dim, activation='tanh')  # 输出 [-1, 1]
        ])

        model.compile(
            optimizer=keras.optimizers.Adam(learning_rate=self.learning_rate),
            loss='mse',
            metrics=['mae']
        )

        self.model = model
        self.is_built = True
        return model

    def preprocess_data(self,
                        features: pd.DataFrame,
                        feature_columns: List[str]) -> Tuple[np.ndarray, np.ndarray]:
        """预处理数据

        Args:
            features: 特征DataFrame
            feature_columns: 特征列名列表

        Returns:
            (X, y) 元组，X为输入序列，y为目标值
        """
        self.feature_columns = feature_columns

        # 归一化特征
        data = features[feature_columns].values
        self.scaler = MinMaxScaler(feature_range=(-1, 1))
        data_scaled = self.scaler.fit_transform(data)

        # 构建序列
        X, y = [], []
        target_idx = feature_columns.index('target') if 'target' in feature_columns else -1

        for i in range(len(data_scaled) - self.sequence_length):
            X.append(data_scaled[i:i + self.sequence_length])
            if target_idx >= 0:
                y.append(data_scaled[i + self.sequence_length, target_idx])
            else:
                y.append(0)

        return np.array(X), np.array(y)

    def train(self,
              X_train: np.ndarray,
              y_train: np.ndarray,
              X_val: np.ndarray,
              y_val: np.ndarray,
              epochs: int = 50,
              batch_size: int = 32,
              verbose: int = 1) -> keras.callbacks.History:
        """训练模型

        Args:
            X_train: 训练集输入
            y_train: 训练集标签
            X_val: 验证集输入
            y_val: 验证集标签
            epochs: 训练轮数
            batch_size: 批大小
            verbose: 输出级别

        Returns:
            训练历史
        """
        if not self.is_built or self.model is None:
            raise RuntimeError("模型未构建，请先调用 build_model()")

        if not LSTMModel.TF_AVAILABLE:
            raise ImportError("TensorFlow未安装")

        # 早停回调
        early_stop = keras.callbacks.EarlyStopping(
            monitor='val_loss',
            patience=10,
            restore_best_weights=True
        )

        # 学习率调度
        reduce_lr = keras.callbacks.ReduceLROnPlateau(
            monitor='val_loss',
            factor=0.5,
            patience=5,
            min_lr=1e-6
        )

        # 训练
        history = self.model.fit(
            X_train, y_train,
            validation_data=(X_val, y_val),
            epochs=epochs,
            batch_size=batch_size,
            verbose=verbose,
            callbacks=[early_stop, reduce_lr]
        )

        return history

    def predict(self, X: np.ndarray) -> np.ndarray:
        """预测

        Args:
            X: 输入序列

        Returns:
            预测结果
        """
        if not self.is_built or self.model is None:
            raise RuntimeError("模型未构建，请先调用 build_model()")

        predictions = self.model.predict(X, verbose=0)
        return predictions.flatten()

    def save(self, name: str = "lstm_model") -> str:
        """保存模型

        Args:
            name: 模型名称

        Returns:
            保存路径
        """
        if not self.is_built or self.model is None:
            raise RuntimeError("模型未构建")

        model_path = self.model_dir / f"{name}.keras"
        scaler_path = self.model_dir / f"{name}_scaler.pkl"
        config_path = self.model_dir / f"{name}_config.pkl"

        # 保存模型
        # 使用.keras格式避免HDF5兼容性问题
        model_path = self.model_dir / f"{name}.keras"
        self.model.save(model_path)

        # 保存归一化器
        with open(scaler_path, 'wb') as f:
            pickle.dump(self.scaler, f)

        # 保存配置
        config = {
            'sequence_length': self.sequence_length,
            'hidden_size': self.hidden_size,
            'num_layers': self.num_layers,
            'dropout': self.dropout,
            'feature_columns': self.feature_columns
        }
        with open(config_path, 'wb') as f:
            pickle.dump(config, f)

        return str(model_path)

    def load(self, name: str = "lstm_model") -> None:
        """加载模型

        Args:
            name: 模型名称
        """
        if not LSTMModel.TF_AVAILABLE:
            raise ImportError("TensorFlow未安装")

        # 尝试.keras格式，回退到.h5格式
        model_path_keras = self.model_dir / f"{name}.keras"
        model_path_h5 = self.model_dir / f"{name}.h5"

        if model_path_keras.exists():
            model_path = model_path_keras
        elif model_path_h5.exists():
            model_path = model_path_h5
        else:
            raise FileNotFoundError(f"模型文件不存在: {model_path_keras} 或 {model_path_h5}")
        scaler_path = self.model_dir / f"{name}_scaler.pkl"
        config_path = self.model_dir / f"{name}_config.pkl"

        if not model_path.exists():
            raise FileNotFoundError(f"模型文件不存在: {model_path}")

        # 加载模型
        self.model = keras.models.load_model(model_path)
        self.is_built = True

        # 加载归一化器
        with open(scaler_path, 'rb') as f:
            self.scaler = pickle.load(f)

        # 加载配置
        with open(config_path, 'rb') as f:
            config = pickle.load(f)
            self.sequence_length = config['sequence_length']
            self.hidden_size = config['hidden_size']
            self.num_layers = config['num_layers']
            self.dropout = config['dropout']
            self.feature_columns = config['feature_columns']


class SignalGenerator:
    """信号生成器

    基于LSTM模型预测结果生成交易信号。
    """

    def __init__(self,
                 model: LSTMModel,
                 signal_threshold: float = 0.1,
                 confidence_window: int = 5):
        """初始化信号生成器

        Args:
            model: LSTM模型实例
            signal_threshold: 信号强度阈值
            confidence_window: 置信度计算窗口
        """
        self.model = model
        self.signal_threshold = signal_threshold
        self.confidence_window = confidence_window

    def generate(self,
                 symbols: List[str],
                 start: str,
                 end: str,
                 data_func) -> pd.DataFrame:
        """生成信号

        Args:
            symbols: 证券代码列表
            start: 开始日期
            end: 结束日期
            data_func: 数据获取函数

        Returns:
            包含信号的DataFrame
        """
        all_signals = []

        for symbol in symbols:
            # 获取数据
            try:
                df = data_func(symbol, start, end)
            except Exception as e:
                print(f"获取{symbol}数据失败: {e}")
                continue

            if df.empty:
                continue

            # 计算特征
            feature_engine = FeatureEngine()
            features = feature_engine.engineer_all(df)

            # 准备预测数据
            feature_columns = [c for c in features.columns if c != 'target']

            # 如果模型未构建，使用默认配置
            if not self.model.is_built:
                self.model.build_model(input_dim=len(feature_columns))

            # 构建序列
            data = features[feature_columns].values
            if len(data) < self.model.sequence_length:
                continue

            data_scaled = self.model.scaler.transform(data)

            X = []
            for i in range(len(data_scaled) - self.model.sequence_length + 1):
                X.append(data_scaled[i:i + self.model.sequence_length])
            X = np.array(X)

            # 预测
            predictions = self.model.predict(X)

            # 生成信号DataFrame
            signal_dates = features.index[self.model.sequence_length - 1:-1]

            for i, date in enumerate(signal_dates):
                signal = predictions[i]

                # 计算置信度（基于预测的稳定性）
                recent_predictions = predictions[max(0, i - self.confidence_window + 1):i + 1]
                confidence = 1.0 - np.std(recent_predictions) if len(recent_predictions) > 1 else 0.5

                # 计算上涨概率
                probability = (signal + 1) / 2  # 映射到 [0, 1]

                all_signals.append({
                    'symbol': symbol,
                    'date': date,
                    'signal': signal,
                    'confidence': confidence,
                    'probability': probability,
                    'prediction': predictions[i] if i < len(predictions) else 0
                })

        return pd.DataFrame(all_signals)

    def rank_signals(self, signals: pd.DataFrame, top_n: int = 10) -> pd.DataFrame:
        """对信号排序

        Args:
            signals: 信号DataFrame
            top_n: 返回前N个信号

        Returns:
            排序后的信号DataFrame
        """
        # 计算综合评分
        signals = signals.copy()
        signals['score'] = signals['signal'] * signals['confidence']

        # 按评分排序
        signals = signals.sort_values('score', ascending=False)

        # 只保留有效信号
        signals = signals[signals['confidence'] > 0.5]

        return signals.head(top_n)

    def generate_signals_for_latest(self,
                                      symbol: str,
                                      data_df: pd.DataFrame) -> Dict:
        """为最新数据生成信号

        Args:
            symbol: 证券代码
            data_df: 数据DataFrame

        Returns:
            信号字典
        """
        feature_engine = FeatureEngine()
        features = feature_engine.engineer_all(data_df)

        feature_columns = [c for c in features.columns if c != 'target']

        if not self.model.is_built:
            self.model.build_model(input_dim=len(feature_columns))

        data = features[feature_columns].values
        data_scaled = self.model.scaler.transform(data)

        # 只取最后序列长度的数据
        X = data_scaled[-self.model.sequence_length:].reshape(1, self.model.sequence_length, -1)

        prediction = self.model.predict(X)[0]
        confidence = 0.8  # 最新数据置信度较高

        return {
            'symbol': symbol,
            'signal': float(prediction),
            'confidence': float(confidence),
            'probability': float((prediction + 1) / 2),
            'timestamp': datetime.now()
        }


def get_lstm_engine(model_dir: str = "models/lstm") -> SignalGenerator:
    """获取LSTM信号引擎

    Args:
        model_dir: 模型目录

    Returns:
        SignalGenerator实例
    """
    model = LSTMModel(model_dir=model_dir)
    signal_gen = SignalGenerator(model)
    return signal_gen
