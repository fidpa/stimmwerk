"""
test_atem.py - Atemerkennung ohne PyTorch: Gewichte laden, Merkmale, Netz, Tiefpass, Absenkung

Merkmale und Netz werden gegen Werte aus dem ursprünglichen Nachbau mit torch und librosa
geprüft (tests/erwartet/atem_referenz.json, erzeugt von tests/atem_referenz.py). Die echten
Gewichte von Respiro-en braucht kein Test; die Checkpoints baut der Test selbst, im Format von
torch (Zip mit data.pkl), aus rohen Pickle-Opcodes.

Usage:
    .venv/bin/python -m unittest tests.test_atem -v
"""

import importlib.util
import json
import pickle
import shutil
import struct
import sys
import tempfile
import unittest
import unittest.mock
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "werkzeuge"))
sys.path.insert(0, str(REPO / "tests"))

ABHAENGIG = all(importlib.util.find_spec(m) for m in ("numpy", "scipy", "soundfile"))
REFERENZ = REPO / "tests" / "erwartet" / "atem_referenz.json"

# Pickle-Opcodes (Protokoll 2), wie torch.save sie für ein State-Dict schreibt
PROTO, STOP, MARK, TUPLE, REDUCE = b"\x80\x02", b".", b"(", b"t", b"R"
EMPTY_TUPLE, EMPTY_DICT, SETITEMS, BINPERSID, NEWFALSE = b")", b"}", b"u", b"Q", b"\x89"


def _text(s: str) -> bytes:
    roh = s.encode("utf-8")
    return b"X" + struct.pack("<I", len(roh)) + roh


def _zahl(n: int) -> bytes:
    return b"J" + struct.pack("<i", n)


def _global(modul: str, name: str) -> bytes:
    return b"c" + f"{modul}\n{name}\n".encode()


def _ordered_dict() -> bytes:
    return _global("collections", "OrderedDict") + EMPTY_TUPLE + REDUCE


def _tensor(key: str, typ: str, numel: int, offset: int, size: tuple, stride: tuple) -> bytes:
    pid = MARK + _text("storage") + _global("torch", typ) + _text(key) + _text("cuda:0") \
        + _zahl(numel) + TUPLE
    return (_global("torch._utils", "_rebuild_tensor_v2") + MARK + pid + BINPERSID
            + _zahl(offset) + MARK + b"".join(_zahl(n) for n in size) + TUPLE
            + MARK + b"".join(_zahl(n) for n in stride) + TUPLE
            + NEWFALSE + _ordered_dict() + TUPLE + REDUCE)


def _checkpoint(pfad: Path, eintraege: list[tuple[str, bytes]], speicher: dict[str, bytes],
                ganz: bytes | None = None) -> Path:
    """Zip wie torch.save: data.pkl mit {"model": OrderedDict}, Speicher unter data/."""
    if ganz is None:
        modell = _ordered_dict() + MARK + b"".join(_text(k) + v for k, v in eintraege) + SETITEMS
        ganz = PROTO + EMPTY_DICT + MARK + _text("model") + modell + SETITEMS + STOP
    with zipfile.ZipFile(pfad, "w") as z:
        z.writestr("archiv/data.pkl", ganz)
        z.writestr("archiv/byteorder", "little")
        for key, roh in speicher.items():
            z.writestr(f"archiv/data/{key}", roh)
    return pfad


@unittest.skipUnless(ABHAENGIG, "numpy, scipy und soundfile fehlen")
class Gewichte(unittest.TestCase):
    """Der eingeschränkte Unpickler liest Tensoren und weist alles andere ab."""

    def setUp(self):
        import atem
        import numpy as np
        self.np, self.atem = np, atem
        self.tmp = Path(tempfile.mkdtemp(prefix="atem"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _klein(self, tensor: bytes, roh: bytes) -> Path:
        return _checkpoint(self.tmp / "klein.pt", [("fc.bias", tensor)], {"0": roh})

    def _laden(self, pfad: Path):
        return self.atem.load_checkpoint(pfad, sha256=None)

    def test_laedt_den_checkpoint_mit_geteiltem_speicher(self):
        import atem_referenz
        np = self.np
        gewichte = atem_referenz.gewichte(self.atem.expected_shapes())
        eintraege, speicher = [], {}
        # Wie im echten Checkpoint: die acht Tensoren des LSTM in einem Speicher mit Versatz,
        # num_batches_tracked als nulldimensionaler LongStorage
        lstm = sorted(k for k in gewichte if k.startswith("lstm."))
        speicher["lstm"] = b"".join(gewichte[k].tobytes() for k in lstm)
        gesamt, versatz = sum(gewichte[k].size for k in lstm), 0
        for k in lstm:
            form = gewichte[k].shape
            schritt = tuple(int(np.prod(form[i + 1:])) for i in range(len(form)))
            eintraege.append((k, _tensor("lstm", "FloatStorage", gesamt, versatz, form, schritt)))
            versatz += gewichte[k].size
        for nr, (k, w) in enumerate(sorted(x for x in gewichte.items() if x[0] not in lstm)):
            schritt = tuple(int(np.prod(w.shape[i + 1:])) for i in range(w.ndim))
            eintraege.append((k, _tensor(str(nr), "FloatStorage", w.size, 0, w.shape, schritt)))
            speicher[str(nr)] = w.tobytes()
            if k.endswith("sequential.3.running_var"):
                zaehler = k.replace("running_var", "num_batches_tracked")
                eintraege.append((zaehler, _tensor(f"n{nr}", "LongStorage", 1, 0, (), ())))
                speicher[f"n{nr}"] = struct.pack("<q", 1000)
        geladen = self._laden(_checkpoint(self.tmp / "voll.pt", eintraege, speicher))
        self.assertEqual(set(geladen), set(gewichte))
        for k, w in gewichte.items():
            np.testing.assert_array_equal(geladen[k], w, err_msg=k)

    def test_weist_ein_fremdes_global_ab(self):
        boese = PROTO + _global("os", "system") + MARK + _text("echo") + TUPLE + REDUCE + STOP
        with self.assertRaisesRegex(pickle.UnpicklingError, "os.system"):
            self._laden(_checkpoint(self.tmp / "boese.pt", [], {}, ganz=boese))

    def test_weist_einen_fremden_speichertyp_ab(self):
        tensor = _tensor("0", "DoubleStorage", 128, 0, (128,), (1,))
        with self.assertRaises(pickle.UnpicklingError):
            self._laden(self._klein(tensor, b"\x00" * 1024))

    def test_weist_zu_kurzen_speicher_ab(self):
        tensor = _tensor("0", "FloatStorage", 128, 0, (128,), (1,))
        with self.assertRaisesRegex(pickle.UnpicklingError, "Länge"):
            self._laden(self._klein(tensor, b"\x00" * 100))

    def test_weist_nicht_zusammenhaengende_tensoren_ab(self):
        tensor = _tensor("0", "FloatStorage", 6, 0, (2, 3), (1, 2))
        with self.assertRaisesRegex(pickle.UnpicklingError, "zusammenhängend"):
            self._laden(self._klein(tensor, b"\x00" * 24))

    def test_weist_tensoren_ueber_den_speicher_hinaus_ab(self):
        tensor = _tensor("0", "FloatStorage", 6, 4, (4,), (1,))
        with self.assertRaisesRegex(pickle.UnpicklingError, "hinaus"):
            self._laden(self._klein(tensor, b"\x00" * 24))

    def test_weist_fehlende_schluessel_ab(self):
        tensor = _tensor("0", "FloatStorage", 128, 0, (128,), (1,))
        with self.assertRaisesRegex(ValueError, "Schlüssel"):
            self._laden(self._klein(tensor, b"\x00" * 512))

    def test_weist_eine_fremde_pruefsumme_ab(self):
        tensor = _tensor("0", "FloatStorage", 128, 0, (128,), (1,))
        with self.assertRaises(self.atem.ChecksumError):
            self.atem.load_checkpoint(self._klein(tensor, b"\x00" * 512))

    def test_faellt_bei_fremder_datei_auf_die_gepruefte_revision_zurueck(self):
        aufrufe = []

        def herunterladen(repo, datei, revision=None):
            aufrufe.append(revision)
            return str(self.tmp / ("alt.pt" if revision else "neu.pt"))

        def laden(pfad, sha256=self.atem.MODEL_SHA256):
            if pfad.endswith("neu.pt"):
                raise self.atem.ChecksumError(pfad)
            return {"geladen": pfad}

        hub = unittest.mock.MagicMock(hf_hub_download=herunterladen)
        with unittest.mock.patch.dict(sys.modules, {"huggingface_hub": hub}), \
                unittest.mock.patch.object(self.atem, "load_checkpoint", laden), \
                unittest.mock.patch.object(self.atem, "_weights", None), \
                self.assertLogs("atem", "WARNING"):
            self.atem.load()
            self.assertEqual(self.atem._weights, {"geladen": str(self.tmp / "alt.pt")})
        self.assertEqual(aufrufe, [None, self.atem.MODEL_REVISION])
        self.assertEqual(len(self.atem.MODEL_REVISION), 40)  # voller Hash, sonst fragt der Hub


@unittest.skipUnless(ABHAENGIG, "numpy, scipy und soundfile fehlen")
class WieTorch(unittest.TestCase):
    """Merkmale und Netz gegen den ursprünglichen Nachbau mit librosa und torch."""

    @classmethod
    def setUpClass(cls):
        cls.ref = json.loads(REFERENZ.read_text(encoding="utf-8"))

    def test_merkmale_wie_librosa(self):
        import atem
        import atem_referenz
        import numpy as np
        y = atem_referenz.probe()
        f = atem.features(y)
        np.testing.assert_allclose(f[0], np.array(self.ref["mel"]), atol=0.01, rtol=0)
        np.testing.assert_allclose(f[1, 0], np.array(self.ref["varianz"]), atol=0.01, rtol=0)
        # ZCR wie die Schleife von breath-removal
        p = np.pad(y, (200, 200))
        schleife = [np.sum(np.abs(np.sign(p[i * 160 + 1:i * 160 + 400])
                                  - np.sign(p[i * 160:i * 160 + 399]))) * 0.5 / 400
                    for i in range(f.shape[2])]
        np.testing.assert_allclose(f[2, 0], schleife, rtol=1e-6)

    def test_netz_wie_torch(self):
        import atem
        import atem_referenz
        import numpy as np
        erwartet = np.array(self.ref["logits"])
        # Eine flache Referenz prüfte zu wenig (atem_referenz.MIN_STREUUNG)
        self.assertGreater(erwartet.std(), atem_referenz.MIN_STREUUNG)
        logits = atem.logits(atem_referenz.netz_eingabe(),
                             atem_referenz.gewichte(atem.expected_shapes()))
        self.assertTrue(np.isfinite(logits).all())
        np.testing.assert_allclose(logits, erwartet, atol=1e-3, rtol=0, equal_nan=False)


@unittest.skipUnless(ABHAENGIG, "numpy, scipy und soundfile fehlen")
class Erkennung(unittest.TestCase):
    """Tiefpass vor dem Resampling, kurze Eingaben, Absenkung mit Rampen."""

    def setUp(self):
        import atem
        import numpy as np
        self.np, self.atem = np, atem

    def test_tiefpass_wie_soxr_hq(self):
        from scipy.signal import freqz
        h = self.atem._lowpass(2, 3)  # 24 auf 16 kHz, gerechnet bei 48 kHz
        _, antwort = freqz(h, worN=[7000, 7300, 8000, 8500], fs=48000)
        db = 20 * self.np.log10(self.np.abs(antwort))
        self.assertLess(abs(db[0]), 0.01)  # Durchlass bis 91,3 % von 8 kHz
        self.assertLess(abs(db[1]), 0.01)
        self.assertLess(db[2], -120)  # ab 8 kHz gesperrt
        self.assertLess(db[3], -120)

    def test_resampling_haelt_die_laenge(self):
        y = self.np.zeros(24000, self.np.float32)
        self.assertEqual(len(self.atem._resample16(y, 24000)), 16000)
        self.assertEqual(len(self.atem._resample16(self.np.zeros(44100), 44100)), 16000)

    def test_kurze_eingabe_ohne_treffer_und_ohne_gewichte(self):
        # Unter 480 Samples bei 16 kHz passt der erste Faltungsschritt nicht
        def nicht_laden():
            raise AssertionError("load() darf hier nicht laufen")

        with unittest.mock.patch.object(self.atem, "load", nicht_laden):
            self.assertEqual(self.atem.detect(self.np.zeros(479, self.np.float32), 16000), [])
            self.assertEqual(self.atem.detect(self.np.zeros(700, self.np.float32), 24000), [])

    def test_absenkung_mit_rampen(self):
        sr = 16000
        y = self.np.ones(2 * sr, self.np.float32)
        treffer = [(0.5, 1.0), (1.5, 1.52)]  # der zweite ist kürzer als zwei Rampen
        with unittest.mock.patch.object(self.atem, "detect", return_value=treffer):
            aus, n = self.atem.attenuate(y, sr, db=18.0)
        self.assertEqual((n, len(aus)), (2, len(y)))
        self.assertAlmostEqual(float(aus[int(0.75 * sr)]), 10 ** (-18 / 20), places=6)
        self.assertEqual(float(aus[int(0.25 * sr)]), 1.0)
        self.assertEqual(float(aus[int(1.51 * sr)]), 1.0)
        rampe = aus[int(0.5 * sr):int(0.53 * sr)]
        self.assertTrue((self.np.diff(rampe) <= 0).all())  # fällt weich ab, ohne Sprung


if __name__ == "__main__":
    unittest.main()
