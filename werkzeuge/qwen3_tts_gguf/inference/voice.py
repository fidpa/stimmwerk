"""
voice.py - 音色锚点准备链
json / 音频文件 / TTSResult -> 规范化的 TTSResult (补 spk_emb、补 final_state)。
自 TTSStream._set_voice_from_* 迁移，GUI 与 Stream 共用。
"""
from pathlib import Path
from typing import Optional, Union

from . import logger
from .schema.result import TTSResult
from .utils.audio import load_audio

AUDIO_EXTS = {".wav", ".mp3", ".flac", ".m4a", ".opus"}


def prepare_voice(engine, tokenizer, source: Union[TTSResult, str, Path],
                  text: Optional[str] = None) -> Optional[TTSResult]:
    """
    构造并规范化音色锚点。Wirft bei jedem Fehler.
    source 为音频文件时 text 用作锚点文本 (可传空串)。
    """
    if isinstance(source, TTSResult):
        res = source
    else:
        p = Path(source)
        if p.suffix.lower() == ".json":
            if not p.exists():
                raise FileNotFoundError(f"Stimmanker fehlt: {p}")
            res = TTSResult.from_json(str(p))
        elif p.suffix.lower() in AUDIO_EXTS:
            res = _from_audio(engine, tokenizer, p, text or "")
        else:
            raise ValueError(f"Nicht unterstützte Quelle für den Stimmanker: {p.suffix}")

    if not _normalize(engine, res):
        raise ValueError("Ungültiger Stimmanker (keine Codes oder kein Text)")
    return res


def _from_audio(engine, tokenizer, wav_path: Path, text: str) -> TTSResult:
    """从音频文件提取音色特征 (codes + spk_emb)"""
    samples = load_audio(wav_path)
    if samples is None:
        raise RuntimeError(f"Referenz nicht lesbar: {wav_path}")
    codes = engine.codec_encoder.encode(samples)
    spk_emb = engine.speaker_encoder.encode(samples)
    return TTSResult(text=text, text_ids=tokenizer.encode(text).ids,
                     spk_emb=spk_emb, codes=codes)


def _normalize(engine, res: TTSResult) -> bool:
    """规范化锚点：缺 spk_emb 则解码补齐；维度不匹配则重编码；缺 final_state 则预解码对齐"""
    if not res.is_valid_anchor:
        return False

    if res.spk_emb is None and len(res.codes) > 0:
        logger.info("🎤 音色向量缺失，正在从 codes 解码音频并提取...")
        if res.audio is None:
            engine.decode(res)
        engine.encode(res)

    if res.spk_emb is not None and res.spk_emb.shape[-1] != engine.talker_model.n_embd:
        logger.info(f"🔄 维度不匹配 ({res.spk_emb.shape[-1]}->{engine.talker_model.n_embd})，正在转换...")
        if res.audio is None:
            engine.decode(res)
        engine.encode(res)

    if engine.decoder and res.final_state is None and len(res.codes) > 0:
        logger.info("🧠 缺少解码器上下文记忆 (final_state)，正在执行预解码以对齐记忆...")
        engine.decode(res)

    return True
