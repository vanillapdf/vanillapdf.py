"""Isolate the shared_signing_key crash (FINDINGS.md, bug 4).

    python stress/probe_sign.py open|keyload|separate|shared

Only `shared` (one key and settings object signing on 8 threads) crashes.
"""
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNING_KEY, SIGNING_KEY_PASSWORD, build_pdf
from vanillapdf import (
    Document,
    DocumentSignatureSettings,
    File,
    InputOutputStream,
    MessageDigestAlgorithm,
    PKCS12Key,
)

variant = sys.argv[1]
directory = Path(tempfile.mkdtemp())
build_pdf(directory / "p.pdf", 5)
data = (directory / "p.pdf").read_bytes()
THREADS, ITER = 8, 15


def sign_with(settings):
    with Document.open_bytes(data) as doc, InputOutputStream.create_from_memory() as stream:
        with File.create_stream(stream, "signed") as destination:
            doc.sign(destination, settings)


def make_settings():
    key = PKCS12Key.create_from_file(str(SIGNING_KEY), SIGNING_KEY_PASSWORD)
    signing_key = key.to_signing_key()
    settings = DocumentSignatureSettings.create()
    settings.digest = MessageDigestAlgorithm.SHA256
    settings.set_signing_key(signing_key)
    return key, signing_key, settings


shared = make_settings() if variant == "shared" else None


def work(i):
    for _ in range(ITER):
        if variant == "open":
            with Document.open_bytes(data) as doc:
                doc.get_catalog().close()
        elif variant == "shared":
            sign_with(shared[2])
        elif variant == "separate":
            own = make_settings()
            sign_with(own[2])
        elif variant == "keyload":
            k, s, st = make_settings()
            st.close(); s.close(); k.close()


threads = [threading.Thread(target=work, args=(i,)) for i in range(THREADS)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print(variant, "survived")
