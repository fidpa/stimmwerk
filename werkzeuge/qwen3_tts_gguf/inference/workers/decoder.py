import multiprocessing as mp
import os
import queue
import time
import traceback
import numpy as np
from .. import logger
from ..schema.protocol import DecodeRequest, DecoderResponse, DecoderSession

# Wie oft der Decoder-Prozess nachsieht, ob sein Elternprozess noch lebt (Sekunden). Ohne diese
# Prüfung bliebe er nach einem harten Ende des Dienstes (taskkill /F) als Waise stehen.
ELTERN_TAKT = 2.0


def handle_decode_task(req: DecodeRequest, decoder, sessions, response_queue, record_queue=None):
    """处理单次解码任务 (顶层解耦函数)"""
    codes_all = np.array(req.codes, dtype=np.int64)
    if codes_all.ndim == 1:
        codes_all = codes_all.reshape(-1, 16)

    # 获取或初始化会话信息
    session = sessions.get(req.task_id, DecoderSession())
    current_state = session.state
    curr_index = session.index
    if current_state is None and req.state is not None:
        current_state = req.state

    is_task_final = req.is_final or (req.msg_type == "DECODE")

    try:
        t0 = time.time()
        # StatefulDecoder.decode 内部会自动处理分片和历史采样点抵消
        audio, new_state = decoder.decode(codes_all, state=current_state, is_final=is_task_final)
        dt = time.time() - t0

        # 更新会话状态
        session.state = new_state
        session.index += 1
        sessions[req.task_id] = session

        # 回传音频
        pcm_data = audio.copy() if len(audio) > 0 else np.array([], dtype=np.float32)
        response_queue.put(DecoderResponse(
            msg_type="AUDIO",
            task_id=req.task_id,
            index=curr_index,
            audio=pcm_data,
            compute_time=dt
        ))

        if len(audio) > 0 and record_queue:
            record_queue.put(audio.copy())

        if is_task_final:
            # 信号: FINISH 表示结束，携带最后的状态。使用当前的 index (已自增)
            response_queue.put(DecoderResponse(
                msg_type="FINISH",
                task_id=req.task_id,
                index=session.index,
                state=new_state
            ))
            if req.task_id in sessions: del sessions[req.task_id]

    except Exception as e:  # jeder Fehler geht als ERROR an den Proxy, der ihn wirft
        logger.error("Decoder-Fehler: %s\n%s", e, traceback.format_exc())
        if req.task_id in sessions: del sessions[req.task_id]
        response_queue.put(DecoderResponse(msg_type="ERROR", task_id=req.task_id,
                                           error=f"{type(e).__name__}: {e}"[:300]))
        response_queue.put(DecoderResponse(msg_type="FINISH", task_id=req.task_id))


def decoder_worker_proc(codes_queue, pcm_queue, decoder_onnx_path, onnx_provider='CPU', chunk_size=12, record_queue=None):
    """
    解码子进程工人 (DecoderWorker)。
    支持多会话状态管理 (Session-based State Management)。
    Endet, wenn der Elternprozess nicht mehr lebt.
    """
    from ..decoder import StatefulDecoder
    os.environ["OMP_NUM_THREADS"] = "4"
    eltern = mp.parent_process()

    try:
        decoder = StatefulDecoder(decoder_onnx_path, onnx_provider=onnx_provider, chunk_size=chunk_size)
    except Exception as e:  # jeder Fehler beim Laden geht als ERROR an den Proxy
        pcm_queue.put(DecoderResponse(msg_type="ERROR", task_id="decoder",
                                      error=f"{type(e).__name__}: {e}"[:300]))
        return
    pcm_queue.put(DecoderResponse(msg_type="READY", task_id="decoder"))

    sessions = {} # {task_id: DecoderState}

    try:
        while True:
            try:
                req: DecodeRequest = codes_queue.get(timeout=ELTERN_TAKT)
            except queue.Empty:
                if eltern is not None and not eltern.is_alive():
                    break
                continue
            if req is None:
                pcm_queue.put(None)
                if record_queue: record_queue.put(None)
                break

            if req.msg_type in ["STOP", "RESET"]:
                if req.task_id in sessions:
                    del sessions[req.task_id]
                if record_queue: record_queue.put("CLEAR")
                continue

            if req.msg_type in ["DECODE", "DECODE_CHUNK"]:
                handle_decode_task(req, decoder, sessions, pcm_queue, record_queue)

    except KeyboardInterrupt:
        pass
    except Exception as e:  # jeder Absturz geht als ERROR an den Proxy
        logger.error("Decoder-Prozess abgestürzt: %s\n%s", e, traceback.format_exc())
        pcm_queue.put(DecoderResponse(msg_type="ERROR", task_id="decoder",
                                      error=f"{type(e).__name__}: {e}"[:300]))
