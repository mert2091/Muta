from __future__ import annotations

import json
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstanceGuard(QObject):
    """Aynı anda yalnızca tek bir Muta örneği çalışmasını garanti eder.

    İkinci kez başlatıldığında yeni süreç açmaz; çalışan örneğe 'SHOW' veya JSON
    komut mesajı (`open`, `quick-convert`, `quick-tool`) gönderir.
    """

    activation_requested = Signal()
    command_received = Signal(object)

    def __init__(self, server_name: str = "Muta_SingleInstance_v1", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._server_name = server_name
        self._server: QLocalServer | None = None

    def try_notify_existing(self, payload: dict | None = None, timeout_ms: int = 350) -> bool:
        """Çalışan bir Muta örneği varsa mesaj gönderir ve True döner."""
        sock = QLocalSocket(self)
        sock.connectToServer(self._server_name)
        if not sock.waitForConnected(timeout_ms):
            sock.abort()
            return False
        if payload:
            raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        else:
            raw = b"SHOW\n"
        sock.write(raw)
        sock.flush()
        sock.waitForBytesWritten(timeout_ms)
        sock.disconnectFromServer()
        return True

    def start_listening(self) -> bool:
        """Birincil örnek olarak yerel IPC sunucusunu başlatır."""
        QLocalServer.removeServer(self._server_name)
        server = QLocalServer(self)
        server.newConnection.connect(self._on_new_connection)
        if not server.listen(self._server_name):
            return False
        self._server = server
        return True

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            client = self._server.nextPendingConnection()
            if client is None:
                continue
            client.waitForReadyRead(250)
            raw = bytes(client.readAll()).decode("utf-8", errors="ignore").strip()
            client.disconnectFromServer()
            client.deleteLater()
            if raw.startswith("{"):
                try:
                    data = json.loads(raw)
                    if isinstance(data, dict):
                        self.command_received.emit(data)
                        continue
                except Exception:
                    pass
            self.activation_requested.emit()

    def close(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        QLocalServer.removeServer(self._server_name)
