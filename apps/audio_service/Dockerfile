FROM python:3.11-slim

# システム依存関係のインストール
RUN apt-get update && apt-get install -y \
    portaudio19-dev \
    python3-pyaudio \
    alsa-utils \
    ffmpeg \
    wget \
    unzip \
    gcc \
    g++ \
    make \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Pythonパッケージのインストール
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Voskモデルのダウンロード（日本語モデル）
RUN mkdir -p /models && \
    cd /models && \
    wget -q https://alphacephei.com/vosk/models/vosk-model-small-ja-0.22.zip && \
    unzip vosk-model-small-ja-0.22.zip && \
    mv vosk-model-small-ja-0.22 vosk-model-ja-0.22 && \
    rm vosk-model-small-ja-0.22.zip

# 音声出力ディレクトリを作成
RUN mkdir -p /data/audio_output

COPY . /app

EXPOSE 5003

CMD ["python", "-m", "audio_service"]
