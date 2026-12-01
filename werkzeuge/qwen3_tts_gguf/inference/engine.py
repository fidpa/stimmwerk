"""
engine.py - Qwen3-TTS 核心引擎
负责资源管理、模型初始化、音频特征提取及渲染。

Wirft bei jedem Fehler beim Laden (fehlende Datei, llama.cpp, Decoder nicht bereit), statt ein
Objekt mit ready = False zu liefern.
"""
import time
from typing import Optional
import numpy as np
from pathlib import Path
from . import llama, logger
from .assets import AssetsManager
from .stream import TTSStream
from .proxy import DecoderProxy
from .encoder import CodecEncoder, SpeakerEncoder

# Dateinamen wie im Original; der Talker in q8_0 statt q5_k (in Phase 0 gemessen).
DATEIEN = {
    "talker_gguf": "qwen3_tts_talker.q8_0.gguf",
    "predictor_gguf": "qwen3_tts_predictor.q8_0.gguf",
    "decoder_onnx": "qwen3_tts_decoder.fp16.onnx",
    "codec_enc_onnx": "qwen3_tts_codec_encoder.fp16.onnx",
    "spk_enc_onnx": "qwen3_tts_speaker_encoder.fp16.onnx",
    "tokenizer": "tokenizer.json",
}


class TTSEngine:
    """
    Qwen3-TTS 引擎：资源池与 Stream 工厂。
    """
    def __init__(self, model_dir, dll_dir, onnx_provider="CPU", llm_use_gpu=True, chunk_size=12,
                 subprocess_decoder=True, dateien=None, decoder_timeout=60):
        from tokenizers import Tokenizer

        self.ready = False
        self.model_dir = Path(model_dir)
        self.chunk_size = chunk_size
        self.decoder = None
        self.talker_model = None
        self.predictor_model = None

        namen = dict(DATEIEN, **(dateien or {}))
        self.paths = {name: self.model_dir / datei for name, datei in namen.items()}
        missing = [str(p) for p in self.paths.values() if not p.exists()]
        if missing:
            raise FileNotFoundError(f"Modelldateien fehlen: {missing}")

        try:
            t_start = time.time()
            self.assets = AssetsManager(str(self.model_dir))
            self.tokenizer = Tokenizer.from_file(str(self.paths['tokenizer']))
            self.codec_encoder = CodecEncoder(str(self.paths["codec_enc_onnx"]))
            self.speaker_encoder = SpeakerEncoder(str(self.paths["spk_enc_onnx"]))

            # Decoder: Unterprozess (parallel zur Erzeugung) oder im Prozess
            if subprocess_decoder:
                self.decoder = DecoderProxy(str(self.paths["decoder_onnx"]),
                                            onnx_provider=onnx_provider, chunk_size=self.chunk_size)
            else:
                from .decoder import LocalDecoder
                self.decoder = LocalDecoder(str(self.paths["decoder_onnx"]),
                                            onnx_provider=onnx_provider, chunk_size=self.chunk_size)

            # GGUF im Hauptprozess, während der Decoder-Prozess lädt
            llama.init(dll_dir)
            self.talker_model = llama.LlamaModel(self.paths["talker_gguf"], n_gpu_layers=-1,
                                                 use_gpu=llm_use_gpu)
            self.predictor_model = llama.LlamaModel(self.paths["predictor_gguf"], n_gpu_layers=-1,
                                                    use_gpu=llm_use_gpu)

            if subprocess_decoder and not self.decoder.wait_until_ready(timeout=decoder_timeout):
                raise RuntimeError(f"Decoder-Prozess nach {decoder_timeout} s nicht bereit")
            self.ready = True
            logger.info("Engine bereit nach %.1f s", time.time() - t_start)
        except BaseException:
            self.shutdown()
            raise

    def __bool__(self):
        return self.ready

    def create_stream(self, n_ctx=2048, voice_path: Optional[str] = None) -> TTSStream:
        """工厂方法：创建语音流"""
        if not self.ready:
            raise RuntimeError("Engine nicht bereit")
        return TTSStream(self, n_ctx=n_ctx, voice_path=voice_path)

    def encode(self, input) -> Optional[np.ndarray]:
        """快捷入口：提取音色特征 (Speaker Embedding)。支持传入 numpy 数组或 TTSResult。"""
        return self.speaker_encoder.encode(input)

    def decode(self, codes, **kwargs) -> np.ndarray:
        """快捷入口：解码渲染音频。支持传入 numpy 数组 (codes) 或 TTSResult。"""
        return self.decoder.decode(codes, **kwargs)

    def shutdown(self):
        """释放资源，支持重新开启引擎"""
        if getattr(self, '_already_shutdown', False):
            return
        self._already_shutdown = True
        try:
            if self.decoder is not None:
                self.decoder.shutdown()
        finally:
            # 显式解除引用，触发 __del__ 释放资源
            self.talker_model = None
            self.predictor_model = None
            self.ready = False

    def __del__(self):
        self.shutdown()
