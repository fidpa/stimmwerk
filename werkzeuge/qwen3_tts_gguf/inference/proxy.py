"""
proxy.py - 解码器多进程代理
分离自 decoder.py，负责主进程与 Worker 之间的协议通信。

Ohne Abspielprozess (stimmwerk spielt selbst). Ein Fehler des Decoder-Prozesses, sein Ende oder
ein Stillstand ohne Fortschritt wird als DecoderError geworfen, nie als abgeschnittener Ton
zurückgegeben.
"""
import multiprocessing as mp
import atexit
import threading
import queue
import time
import numpy as np
from typing import Optional, Union
from . import logger
from .schema.result import TTSResult, DecodeResult

from .schema.protocol import DecodeRequest, DecoderResponse, DecoderState

# Sekunden ohne jede Meldung des Decoder-Prozesses, nach denen ein Auftrag als gescheitert gilt.
# Je Teilstück kommt eine Meldung; ein Stillstand so lange heißt, der Prozess hängt.
STILLSTAND_FRIST = 60.0


class DecoderError(RuntimeError):
    """Der Decoder-Prozess meldet einen Fehler, lebt nicht mehr oder antwortet nicht."""


class DecoderProxy:
    """
    解码器多进程代理 (DecoderProxy)。

    它负责在独立进程中拉起 DecoderWorker，
    并提供线程安全的任务队列接口。
    """
    def __init__(self, onnx_path: str, onnx_provider: str = 'CPU', chunk_size: int = 12):
        self.onnx_path = onnx_path
        self.onnx_provider = onnx_provider
        self.chunk_size = chunk_size

        # 任务控制
        self.task_counter = 0
        self.active_task_id = 0

        # 通讯队列
        self.codes_q = mp.Queue()     # 主 -> Decoder (DecodeRequest)
        self.result_q = mp.Queue()    # Decoder -> Proxy (DecoderResponse)

        # 进程对象
        self.decoder_proc = None

        # 状态存储
        self.results = {}             # task_id -> list of DecoderResponse
        self.events = {}              # task_id -> threading.Event
        self.errors = {}              # task_id -> Fehlertext
        self.decoder_error = None     # Fehler beim Laden oder Absturz des Decoder-Prozesses
        self.last_message = time.time()
        self.ready_states = {"decoder": False}

        # 解码进度追踪
        self.active_decoder_tasks = set()
        self.decoder_idle = threading.Event()
        self.decoder_idle.set()

        self.stop_listener = False
        self.listener_thread = None

        self.start()

        # 注册自动退出逻辑
        atexit.register(self.shutdown)

    def start(self):
        """启动工作进程"""
        from .workers.decoder import decoder_worker_proc

        # 1. 解调子进程 (Decoder)
        self.decoder_proc = mp.Process(
            target=decoder_worker_proc,
            args=(self.codes_q, self.result_q, self.onnx_path, self.onnx_provider, self.chunk_size),
            daemon=True
        )
        self.decoder_proc.start()

        # 2. 启动本地监听器
        self.listener_thread = threading.Thread(target=self._listen_loop, daemon=True)
        self.listener_thread.start()

    def _listen_loop(self):
        """从结果队列中抓取数据并分类转发 (后台储蓄罐)"""
        while not self.stop_listener:
            try:
                msg = self.result_q.get(timeout=0.1)
                if msg is None: break

                if isinstance(msg, DecoderResponse):
                    self._handle_decoder_msg(msg)

            except queue.Empty:
                continue
            except Exception as e:  # jeder Fehler beendet den Listener; decode() wirft dann
                logger.error("Listener des Decoder-Proxys beendet: %s", e)
                self.decoder_error = f"Listener beendet: {type(e).__name__}: {e}"
                break

    def _handle_decoder_msg(self, msg: DecoderResponse):
        """处理来自解码器的消息"""
        self.last_message = time.time()
        if msg.msg_type == "READY":
            self.ready_states["decoder"] = True
            return

        task_id = msg.task_id

        if msg.msg_type == "ERROR":
            if task_id == "decoder":
                self.decoder_error = msg.error or "unbekannter Fehler"
            else:
                self.errors[task_id] = msg.error or "unbekannter Fehler"
            return

        # A1. 消息累积 (储蓄罐)
        if msg.msg_type == "AUDIO":
            msg.recv_time = time.time() # 记录 Proxy 收到音频的具体时刻
            if task_id not in self.results:
                self.results[task_id] = []

            # 存储完整消息对象，以保留 compute_time
            self.results[task_id].append(msg)

        # A2. 收到结束信号 (闹钟)
        elif msg.msg_type == "FINISH":
            if task_id not in self.results:
                self.results[task_id] = []
            self.results[task_id].append(msg)

            if task_id in self.events:
                self.events[task_id].set()

            # 从活跃解码集合中移除
            if task_id in self.active_decoder_tasks:
                self.active_decoder_tasks.remove(task_id)
                if not self.active_decoder_tasks:
                    self.decoder_idle.set()

    def check_alive(self):
        """Wirft DecoderError, wenn der Decoder-Prozess oder der Listener nicht mehr arbeitet."""
        if self.decoder_error:
            raise DecoderError(f"Decoder-Prozess: {self.decoder_error}")
        if self.decoder_proc is None or not self.decoder_proc.is_alive():
            raise DecoderError("Decoder-Prozess lebt nicht mehr")
        if self.listener_thread is None or not self.listener_thread.is_alive():
            raise DecoderError("Listener des Decoder-Proxys lebt nicht mehr")

    def wait_until_ready(self, timeout=10):
        """阻塞直到所有工作进程就绪"""
        t0 = time.time()
        while time.time() - t0 < timeout:
            if all(self.ready_states.values()):
                return True
            self.check_alive()
            time.sleep(0.1)
        return False

    def join_decoder(self, timeout: Optional[float] = None):
        """阻塞等待解码器完成所有当前任务"""
        self.decoder_idle.wait(timeout=timeout)

    def _wait_finish(self, task_id):
        """Wartet auf FINISH; wirft bei Fehler, Prozessende oder Stillstand."""
        event = self.events[task_id]
        start = time.time()
        while not event.wait(timeout=0.5):
            if task_id in self.errors:
                break
            self.check_alive()
            if time.time() - max(start, self.last_message) > STILLSTAND_FRIST:
                raise DecoderError(f"Decoder-Prozess ohne Fortschritt seit {STILLSTAND_FRIST:.0f} s")
        error = self.errors.pop(task_id, None)
        if error:
            raise DecoderError(f"Decoder-Prozess: {error}")

    def decode(self, input: Union[np.ndarray, TTSResult], task_id="default", is_final: bool = False,
               stream: bool = False, state: Optional["DecoderState"] = None) -> np.ndarray:
        """
        累积式跨进程解码。

        1. 流式推送包 (stream=True): 立即返回空数组，后台自动累积数据。
        2. 离线/终结包 (stream=False 或 is_final=True): 阻塞等待所有片段到齐，拼接并返回完整音频。
        3. 支持传入 TTSResult: 自动提取 codes，并在完成后写回 wav 属性及耗时统计。
        Wirft DecoderError, statt unvollständigen Ton zu liefern.
        """
        self.check_alive()
        # 参数预处理
        if isinstance(input, TTSResult):
            # 如果有参考音频切片，且当前对象没有任何记忆，先解码参考切片以对齐上下文状态
            if input.ref_codes is not None and len(input.ref_codes) > 0 and input.final_state is None:
                res_ref = self.decode(input.ref_codes, task_id=f"{task_id}_ref_init", is_final=True)
                input.final_state = res_ref.final_state
            state = state or input.final_state
            codes = input.codes
            is_final = True
        else:
            codes = input

        # 初始化状态位与储蓄罐
        if task_id not in self.results:
            self.results[task_id] = []
        if task_id not in self.events:
            self.events[task_id] = threading.Event()
        elif not stream:
            self.events[task_id].clear()

        # 追踪活跃任务
        if is_final or not stream:
            self.active_decoder_tasks.add(task_id)
            self.decoder_idle.clear()

        # 构造并发送请求
        # 对于 stream=False (离线模式)，Worker 内部会根据 msg_type="DECODE" 自动判定 is_final
        msg_type = "DECODE_CHUNK" if stream else "DECODE"
        req = DecodeRequest(task_id=task_id, msg_type=msg_type, codes=codes,
                            is_final=is_final, state=state)
        self.codes_q.put(req)

        # 逻辑分支 A: 中间的流式包，无需等待
        if stream and not is_final:
            return np.array([], dtype=np.float32)

        # 逻辑分支 B: 离线模式或流式终包，开始同步等待
        try:
            self._wait_finish(task_id)
            responses = self.results.get(task_id, [])
            result = DecodeResult(responses=responses)
        finally:
            # 清理该任务的残留资源
            self.results.pop(task_id, None)
            self.events.pop(task_id, None)
            self.errors.pop(task_id, None)
            self.active_decoder_tasks.discard(task_id)
            if not self.active_decoder_tasks:
                self.decoder_idle.set()

        # 结果回写 (如果输入是对象)
        if isinstance(input, TTSResult):
            input.audio = result.audio
            input.final_state = result.final_state
            if input.stats:
                input.stats.decoder_compute_times = result.chunk_compute_times

        return result

    def get_decode_result(self, task_id) -> DecodeResult:
        """从储蓄罐中提取已有的 DecodeResult（用于流式过程中的快照统计）"""
        responses = self.results.get(task_id, [])
        return DecodeResult(responses=responses)

    def stop(self, task_id="default"):
        """
        显式停止并清理特定任务。
        通知 Decoder 丢弃该 Session 缓存，随后清理 Proxy 本地缓存。
        """
        self.codes_q.put(DecodeRequest(task_id=task_id, msg_type="STOP"))
        self.active_decoder_tasks.discard(task_id)
        if not self.active_decoder_tasks:
            self.decoder_idle.set()
        self.results.pop(task_id, None)
        self.errors.pop(task_id, None)
        event = self.events.pop(task_id, None)
        if event is not None:
            event.set() # 唤醒可能阻塞在 decode 的线程

    def shutdown(self):
        """关闭所有子进程"""
        self.stop_listener = True

        # 1. 向子进程发送毒丸
        try:
            if self.decoder_proc and self.decoder_proc.is_alive():
                self.codes_q.put(None)
        except (OSError, ValueError):
            pass

        # 2. 清理子进程
        p = self.decoder_proc
        if p and p.is_alive():
            p.join(timeout=2.0)
            if p.is_alive():
                p.terminate()
                p.join(timeout=2.0)

        # 3. 停止监听线程
        if self.listener_thread:
            self.listener_thread.join(timeout=0.3)

        # 4. 清理并销毁队列
        for q in [self.codes_q, self.result_q]:
            try:
                q.cancel_join_thread()
                while not q.empty():
                    q.get_nowait()
                q.close()
            except (OSError, ValueError, queue.Empty):
                pass
