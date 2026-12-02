"""Non-blocking JSON-lines serial worker. The worker owns and closes its port."""
from __future__ import annotations
import json
import logging
import queue
import threading
import time
from typing import Any
from .data_processing import validate_measurement

log = logging.getLogger(__name__)


def available_ports() -> list[tuple[str, str]]:
    try:
        from serial.tools import list_ports
        return [(p.device, p.description or p.device) for p in list_ports.comports()]
    except ImportError:
        return []


class SerialManager:
    def __init__(self, max_buffer: int = 1000) -> None:
        self.messages: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=max_buffer)
        self.events: queue.Queue[str] = queue.Queue(maxsize=100)
        self.commands: queue.Queue[str] = queue.Queue(maxsize=20)
        self._stop = threading.Event(); self._thread: threading.Thread | None = None
        self._port = None; self.connected = False; self.last_seq: int | None = None
        self.last_uptime: int | None = None
        self.error: str | None = None
        self.stats = {"valid_messages": 0, "malformed_messages": 0, "duplicate_messages": 0,
                      "sequence_gaps": 0, "dropped_messages": 0}

    def connect(self, port: str, baud: int = 115200) -> None:
        if self._thread and self._thread.is_alive():
            self.disconnect()
        self._stop.clear(); self.error = None; self.last_seq = None; self.last_uptime = None
        self._thread = threading.Thread(target=self._worker, args=(port, baud), daemon=True, name="cte-serial")
        self._thread.start()

    def _worker(self, port: str, baud: int) -> None:
        last_reject: str | None = None
        try:
            import serial
            if hasattr(serial.Serial, "open") and callable(getattr(serial.Serial, "open")):
                port_obj = serial.Serial()
                port_obj.port = port
                port_obj.baudrate = baud
                port_obj.timeout = 0.25
                port_obj.dtr = False
                port_obj.rts = False
                port_obj.open()
                self._port = port_obj
            else:
                self._port = serial.Serial(port, baud, timeout=0.25)
            if hasattr(self._port, "reset_input_buffer"):
                time.sleep(0.05)
                self._port.reset_input_buffer()
            self.connected = True; self._event(f"connected:{port}")
            while not self._stop.is_set():
                raw = self._port.readline()
                if raw:
                    try:
                        text = raw.decode("utf-8").strip()
                        if not text:
                            continue
                        if not text.startswith("{"):
                            # Ignore ESP32 ROM boot chatter lines without flooding rejected_message events.
                            if text.startswith(("ets ", "rst:", "configsip:", "clk_drv:", "mode:", "load:", "entry ", "boot:")):
                                continue
                        msg = json.loads(text)
                        last_reject = None
                        if isinstance(msg, dict) and msg.get("type") == "ack":
                            self._event(f"ack:{msg}")
                        else:
                            msg = validate_measurement(msg)
                            seq = msg["seq"]
                            uptime = msg.get("uptime_ms")
                            if (self.last_uptime is not None and isinstance(uptime, int)
                                    and uptime < self.last_uptime):
                                self._event("device_uptime_reset")
                                self.last_seq = None
                            if self.last_seq is not None and seq <= self.last_seq:
                                self.stats["duplicate_messages"] += 1
                                self._event(f"duplicate_or_stale_sequence:{seq}")
                            else:
                                if self.last_seq is not None and seq > self.last_seq + 1:
                                    self.stats["sequence_gaps"] += seq - self.last_seq - 1
                                    self._event(f"sequence_gap:{self.last_seq}->{seq}")
                                self.last_seq = seq
                                if isinstance(uptime, int): self.last_uptime = uptime
                                self.stats["valid_messages"] += 1
                                try: self.messages.put_nowait(msg)
                                except queue.Full:
                                    self.stats["dropped_messages"] += 1
                                    try: self.messages.get_nowait()
                                    except queue.Empty: pass
                                    self.messages.put_nowait(msg)
                    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                        self.stats["malformed_messages"] += 1
                        reject_msg = f"rejected_message:{exc}"
                        if reject_msg != last_reject:
                            last_reject = reject_msg
                            self._event(reject_msg)
                while not self._stop.is_set():
                    try: command = self.commands.get_nowait()
                    except queue.Empty: break
                    self._port.write((command + "\n").encode("utf-8"))
        except Exception as exc:
            if not self._stop.is_set():
                self.error = str(exc); log.exception("Serial connection failed")
                self._event(f"error:{exc}")
        finally:
            self.connected = False
            if self._port:
                try: self._port.close()
                except Exception: log.exception("Error closing serial port")
            self._port = None; self._event("disconnected")

    def _event(self, event: str) -> None:
        try: self.events.put_nowait(event)
        except queue.Full:
            try: self.events.get_nowait(); self.events.put_nowait(event)
            except queue.Empty: pass

    def drain(self, max_items: int = 100) -> list[dict[str, Any]]:
        output = []
        for _ in range(max_items):
            try: output.append(self.messages.get_nowait())
            except queue.Empty: break
        return output

    def disconnect(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        if self._port:
            try: self._port.close()
            except Exception: pass
        self.connected = False

    def set_sampling_interval(self, interval_ms: int) -> None:
        if not 250 <= int(interval_ms) <= 60000:
            raise ValueError("Sampling interval must be between 250 and 60000 ms.")
        command = json.dumps({"type":"command","schema_version":1,
                              "command":"set_sampling_interval","interval_ms":int(interval_ms)})
        self.commands.put_nowait(command)

    def rescan_onewire(self) -> None:
        command = json.dumps({"type":"command","schema_version":1,"command":"rescan_onewire"})
        self.commands.put_nowait(command)
