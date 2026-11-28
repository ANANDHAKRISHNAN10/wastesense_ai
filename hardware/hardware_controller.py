import logging
import random
import threading
import time
from typing import Dict, Optional, Tuple

try:
    import serial
except ImportError:
    serial = None

logger = logging.getLogger("WasteSense.Hardware")


class HardwareController:
    def __init__(self, port: str = "COM3", baudrate: int = 115200, simulate: bool = True):
        self.port = port
        self.baudrate = baudrate
        self.simulate = simulate
        self.ser = None
        self.connected = False
        self.estop_active = False
        self._lock = threading.RLock()
        self._sim_fills: Dict[int, float] = {i: 0.0 for i in range(1, 10)}

    def connect(self) -> bool:
        with self._lock:
            if self.simulate:
                self.connected = True
                logger.info("HardwareController started in SIMULATED mode.")
                return True

            if serial is None:
                logger.error("pyserial not installed. Run: pip install pyserial")
                return False

            try:
                self.disconnect()
                self.ser = serial.Serial(self.port, self.baudrate, timeout=2.5)
                time.sleep(2.0)  # Wait for Arduino auto-reset
                self.ser.reset_input_buffer()
                self.connected = self._ping_locked()
                if self.connected:
                    logger.info("Connected to microcontroller on %s", self.port)
                return self.connected
            except Exception as exc:
                logger.error("Failed to connect on %s: %s", self.port, exc)
                self.disconnect()
                return False

    def disconnect(self):
        with self._lock:
            if self.ser is not None:
                try:
                    self.ser.close()
                except Exception:
                    pass
                self.ser = None
            self.connected = False

    def _write_and_read_locked(self, cmd: str) -> Optional[str]:
        if self.ser is None:
            return None
        try:
            self.ser.write(f"{cmd}\n".encode("ascii"))
            self.ser.flush()
            return self.ser.readline().decode("ascii", errors="ignore").strip()
        except Exception as exc:
            logger.warning("Serial I/O error (%s). Reconnecting...", exc)
            self.disconnect()
            return None

    def _ping_locked(self) -> bool:
        resp = self._write_and_read_locked("PING")
        self.connected = resp == "PONG"
        return self.connected

    def _send_command(self, cmd: str) -> Optional[str]:
        with self._lock:
            if not self.connected and not self.connect():
                return None
            return self._write_and_read_locked(cmd)

    def ping(self) -> bool:
        if self.simulate:
            return True
        with self._lock:
            if not self.connected:
                return False
            return self._ping_locked()

    def emergency_stop(self) -> bool:
        self.estop_active = True
        if self.simulate:
            logger.warning("[SIM] EMERGENCY STOP ENGAGED.")
            return True
        resp = self._send_command("STOP")
        return resp == "ACK:STOP"

    def resume(self) -> bool:
        self.estop_active = False
        if self.simulate:
            logger.info("[SIM] System RESUMED.")
            return True
        resp = self._send_command("RESUME")
        return resp == "ACK:RESUME"

    def sort_item(self, bin_id: int, travel_delay_ms: int = 300) -> Tuple[bool, Optional[str]]:
        if not 1 <= bin_id <= 9:
            return False, f"Invalid bin_id: {bin_id}"
        if self.estop_active:
            return False, "Emergency stop is active"

        if self.simulate:
            time.sleep(0.25)  # Simulate gate actuation
            with self._lock:
                self._sim_fills[bin_id] = min(100.0, self._sim_fills[bin_id] + random.uniform(2.5, 6.0))
            logger.info("[SIM] Gate %d actuated -> ACK:%d", bin_id, bin_id)
            return True, None

        resp = self._send_command(f"SORT:{bin_id}:{travel_delay_ms}")
        if resp == f"ACK:{bin_id}":
            return True, None
        return False, resp or "Serial timeout / no ACK"

    def reset_bin_fill(self, bin_id: int):
        if 1 <= bin_id <= 9:
            with self._lock:
                self._sim_fills[bin_id] = 0.0

    def read_bin_sensors(self) -> Dict[int, float]:
        if self.simulate:
            with self._lock:
                return dict(self._sim_fills)

        resp = self._send_command("STATUS")
        readings: Dict[int, float] = {}
        if resp and resp.startswith("FILL:"):
            parts = resp.split(":")
            if len(parts) == 3:
                try:
                    readings[int(parts[1])] = float(parts[2])
                except ValueError:
                    logger.warning("Malformed sensor response: %s", resp)
        return readings
