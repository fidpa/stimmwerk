"""
sperre.py - exklusive Dateisperre ohne Warten, gleich auf macOS, Linux und Windows

Unter macOS und Linux fcntl.flock, unter Windows msvcrt.locking auf das erste Byte (wie das
Hook-Skript und filelock, mit dem huggingface_hub dort sperrt). Beide Sperren gehören der
offenen Datei und fallen mit ihrem Schließen oder dem Ende des Prozesses. Unter Windows sperrt
msvcrt verbindlich: Andere Prozesse können das gesperrte Byte dann nicht lesen; Dateien, deren
Inhalt andere lesen, sperrt man so nicht.

datei ist ein offenes Dateiobjekt oder ein Deskriptor aus os.open.
Genutzt von sprechdienst.py (ein Dienst je Socket, Player-Sperre) und modelle.py (ein Download
zur Zeit, Sperren von huggingface_hub).
"""

import os
import sys

if sys.platform == "win32":
    import msvcrt

    def _anfang(datei) -> int:
        """Deskriptor, auf das erste Byte gestellt: msvcrt sperrt ab der aktuellen Stelle."""
        if isinstance(datei, int):
            os.lseek(datei, 0, os.SEEK_SET)
            return datei
        datei.seek(0)
        return datei.fileno()

    def versuchen(datei) -> bool:
        """Sperre nehmen, wenn sie frei ist; False, wenn ein anderer sie hält."""
        try:
            msvcrt.locking(_anfang(datei), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def freigeben(datei) -> None:
        """Sperre lösen, ohne die Datei zu schließen."""
        try:
            msvcrt.locking(_anfang(datei), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
else:
    import fcntl

    def versuchen(datei) -> bool:
        """Sperre nehmen, wenn sie frei ist; False, wenn ein anderer sie hält."""
        try:
            fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def freigeben(datei) -> None:
        """Sperre lösen, ohne die Datei zu schließen."""
        fcntl.flock(datei, fcntl.LOCK_UN)
